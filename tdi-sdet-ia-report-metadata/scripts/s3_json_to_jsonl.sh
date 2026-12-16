#!/usr/bin/env bash
# Convert JSON file(s) in S3 (LangSmith envelope or plain array) to JSONL.
#
# Usage — single file:
#   ./s3_json_to_jsonl.sh s3://src/path/file.json [s3://dst/path/file.json]
#
# Usage — batch (all *.json under a prefix):
#   ./s3_json_to_jsonl.sh s3://src-bucket/prefix/ s3://dst-bucket/prefix/
#   Each file is written to the dst prefix with the same filename.
#
# Options:
#   --profile PROFILE   AWS profile (default: okta-bt-ia-devprod-cicd)
#   --region  REGION    AWS region  (default: us-west-2)
#   --dry-run           Print converted output to stdout, do not upload
#
# Requirements: aws CLI, python3

set -euo pipefail

# ── Defaults ──────────────────────────────────────────────────────────────────
AWS_PROFILE="okta-bt-ia-devprod-cicd"
AWS_REGION="us-west-2"
DRY_RUN=false
INPUT_URI="s3://tdi-ai-langsmith-exports/ai-agents-dev/"
OUTPUT_URI="s3://jsonl-langsmith-logs/ai-agents-dev/"

# ── Arg parsing ───────────────────────────────────────────────────────────────
_INPUT_SET=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --profile) AWS_PROFILE="$2"; shift 2 ;;
    --region)  AWS_REGION="$2";  shift 2 ;;
    --dry-run) DRY_RUN=true;     shift ;;
    s3://*)
      if [[ $_INPUT_SET -eq 0 ]]; then INPUT_URI="$1"; _INPUT_SET=1
      else OUTPUT_URI="$1"; fi
      shift ;;
    *) echo "Unknown argument: $1" >&2; exit 1 ;;
  esac
done

# ── Convert one file ──────────────────────────────────────────────────────────
convert_one() {
  local in_uri="$1" out_uri="$2"

  local existing
  existing="$(aws s3 ls "$out_uri" \
    --profile "$AWS_PROFILE" --region "$AWS_REGION" 2>/dev/null || true)"
  if [[ -n "$existing" ]]; then
    echo "  ⏭  Already exists — skipping"
    return 0
  fi

  local tmp_in tmp_out
  tmp_in="$(mktemp /tmp/s3_json_in.XXXXXX.json)"
  tmp_out="$(mktemp /tmp/s3_json_out.XXXXXX.jsonl)"

  echo "  ⬇  Downloading..."
  aws s3 cp "$in_uri" "$tmp_in" \
    --profile "$AWS_PROFILE" --region "$AWS_REGION" --quiet

  local file_size
  file_size="$(wc -c < "$tmp_in" | tr -d ' ')"
  echo "   ${file_size} bytes"

  echo "  ⚙  Converting JSON → JSONL..."
  python3 - "$tmp_in" "$tmp_out" <<'PYEOF'
import json, sys
src, dst = sys.argv[1], sys.argv[2]
with open(src, "r", encoding="utf-8") as fh:
    raw = json.load(fh)
if isinstance(raw, list):
    records = raw
elif isinstance(raw, dict):
    list_key = next((k for k, v in raw.items() if isinstance(v, list)), None)
    if list_key:
        records = raw[list_key]
        print(f"   Extracting '{list_key}' ({len(records)} records)")
    else:
        records = [raw]
else:
    records = [raw]
with open(dst, "w", encoding="utf-8") as fh:
    for record in records:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
print(f"   {len(records)} records written")
PYEOF

  if [[ "$DRY_RUN" == true ]]; then
    echo "  ── Dry run — first 3 lines ──────────────────────────────────────────"
    head -3 "$tmp_out"
    echo "  ── (upload skipped) ─────────────────────────────────────────────────"
  else
    echo "  ⬆  Uploading → $out_uri"
    aws s3 cp "$tmp_out" "$out_uri" \
      --profile "$AWS_PROFILE" --region "$AWS_REGION" \
      --content-type "application/x-ndjson" --quiet
    echo "  ✅ Done"
  fi

  rm -f "$tmp_in" "$tmp_out"
}

# ── Main ──────────────────────────────────────────────────────────────────────
echo "Profile: $AWS_PROFILE  Region: $AWS_REGION"
echo ""

if [[ "$INPUT_URI" == */ ]]; then
  # ── Batch mode: process all *.json under the prefix ───────────────────────
  IN_PREFIX="${INPUT_URI%/}"
  OUT_PREFIX="${OUTPUT_URI%/}"
  echo "Batch mode"
  echo "  Src : ${IN_PREFIX}/"
  echo "  Dst : ${OUT_PREFIX}/"
  echo ""

  COUNT=0
  while IFS= read -r line; do
    filename="$(echo "$line" | awk '{print $NF}')"
    [[ "$filename" == *.json ]] || continue

    echo "── $filename ──────────────────────────────────────────────────────────"
    convert_one "${IN_PREFIX}/${filename}" "${OUT_PREFIX}/${filename}"
    echo ""
    COUNT=$((COUNT + 1))
  done < <(aws s3 ls "${IN_PREFIX}/" \
    --profile "$AWS_PROFILE" --region "$AWS_REGION")

  echo "Done — ${COUNT} file(s) converted."

else
  # ── Single file mode ──────────────────────────────────────────────────────
  if [[ -z "${OUTPUT_URI:-}" ]]; then
    OUTPUT_URI="${INPUT_URI%.json}.jsonl"
  fi
  echo "Input  : $INPUT_URI"
  echo "Output : $OUTPUT_URI"
  echo ""
  convert_one "$INPUT_URI" "$OUTPUT_URI"
fi

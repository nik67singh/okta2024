#!/bin/bash
#
# patch-openwebui-brand.sh
#
# Injects Okta brand CSS/JS into Open WebUI.
#   CSS  -> build/static/custom.css, which upstream app.html already links from
#           <head>. See locate_custom_css() for why it must be the frontend build
#           copy and not backend/open_webui/static.
#   JS   -> <script> blocks before </body> in the built index.html.
# Idempotent: existing brand blocks are removed and re-inserted.
#
# Usage:
#   ./scripts/patch-openwebui-brand.sh
#   ./scripts/patch-openwebui-brand.sh --verify-only

set -euo pipefail

MODE="apply"
for arg in "$@"; do
  case "$arg" in
    --verify-only)
      MODE="verify"
      ;;
    --help|-h)
      cat <<'USAGE'
Usage: patch-openwebui-brand.sh [--verify-only]

Environment:
  BRAND_ROOT              Default: /app/openwebui-brand
  OPENWEBUI_ROOT          Default: /app
  OPENWEBUI_INDEX_PATH    Optional explicit index.html path
  OPENWEBUI_CSS_PATH      Optional explicit custom.css path
  OPENWEBUI_BRAND_ENABLED Default: true
  OPENWEBUI_BRAND_STRICT  Default: true
  OPENWEBUI_BRAND_VERSION Default: brand.1
USAGE
      exit 0
      ;;
    *)
      echo "Unknown argument: $arg" >&2
      exit 1
      ;;
  esac
done

BRAND_ROOT="${BRAND_ROOT:-/app/openwebui-brand}"
OPENWEBUI_ROOT="${OPENWEBUI_ROOT:-/app}"
OPENWEBUI_INDEX_PATH="${OPENWEBUI_INDEX_PATH:-}"
OPENWEBUI_CSS_PATH="${OPENWEBUI_CSS_PATH:-}"
OPENWEBUI_BRAND_ENABLED="${OPENWEBUI_BRAND_ENABLED:-true}"
OPENWEBUI_BRAND_STRICT="${OPENWEBUI_BRAND_STRICT:-true}"
OPENWEBUI_BRAND_VERSION="${OPENWEBUI_BRAND_VERSION:-brand.1}"

HEAD_START="<!-- OPENWEBUI_BRAND_HEAD_START -->"
HEAD_END="<!-- OPENWEBUI_BRAND_HEAD_END -->"
BODY_START="<!-- OPENWEBUI_BRAND_BODY_START -->"
BODY_END="<!-- OPENWEBUI_BRAND_BODY_END -->"
CSS_START="/* OPENWEBUI_BRAND_CSS_START */"
CSS_END="/* OPENWEBUI_BRAND_CSS_END */"
TMP_DIR=""

log() {
  echo "[openwebui-brand] $*"
}

warn() {
  echo "[openwebui-brand] WARN: $*" >&2
}

die() {
  echo "[openwebui-brand] ERROR: $*" >&2
  exit 1
}

is_true() {
  local value="${1:-false}"
  [[ "$value" == "true" || "$value" == "True" || "$value" == "1" ]]
}

locate_index_file() {
  if [[ -n "$OPENWEBUI_INDEX_PATH" && -f "$OPENWEBUI_INDEX_PATH" ]]; then
    echo "$OPENWEBUI_INDEX_PATH"
    return 0
  fi

  local candidates=(
    "$OPENWEBUI_ROOT/backend/open_webui/static/index.html"
    "$OPENWEBUI_ROOT/open_webui/static/index.html"
    "$OPENWEBUI_ROOT/frontend/build/index.html"
    "$OPENWEBUI_ROOT/frontend/dist/index.html"
    "$OPENWEBUI_ROOT/index.html"
  )

  local candidate
  for candidate in "${candidates[@]}"; do
    if [[ -f "$candidate" ]]; then
      echo "$candidate"
      return 0
    fi
  done

  while IFS= read -r file; do
    if grep -qi '</head>' "$file" && grep -qi '</body>' "$file"; then
      echo "$file"
      return 0
    fi
  done < <(find "$OPENWEBUI_ROOT" -maxdepth 8 -type f -name 'index.html' 2>/dev/null | sort)

  return 1
}

locate_custom_css() {
  if [[ -n "$OPENWEBUI_CSS_PATH" ]]; then
    echo "$OPENWEBUI_CSS_PATH"
    return 0
  fi

  # config.py unlinks every file in STATIC_DIR on import and re-copies from
  # FRONTEND_BUILD_DIR/static, so the frontend build copy is the only durable one —
  # writing to backend/open_webui/static gets wiped on every boot. Backend paths are
  # kept last for API-only images that have no frontend build.
  local candidates=(
    "$OPENWEBUI_ROOT/build/static/custom.css"
    "$OPENWEBUI_ROOT/frontend/build/static/custom.css"
    "$OPENWEBUI_ROOT/backend/open_webui/static/custom.css"
    "$OPENWEBUI_ROOT/open_webui/static/custom.css"
  )

  local candidate
  for candidate in "${candidates[@]}"; do
    if [[ -f "$candidate" || -d "$(dirname "$candidate")" ]]; then
      echo "$candidate"
      return 0
    fi
  done

  return 1
}

assert_required_assets() {
  local required=(
    "okta.tokens.css"
    "okta.overrides.css"
    "okta.runtime.js"
    "okta.ai-cost.js"
    "okta-logo-light.svg"
    "okta-logo-dark.svg"
    "okta-aura-light.svg"
    "okta-aura-dark.svg"
    "Aeonik/Aeonik-Regular.otf"
    "Aeonik/Aeonik-Medium.otf"
    "Aeonik/Aeonik-Bold.otf"
    "DM-Sans/DMSans-Regular.ttf"
    "DM-Sans/DMSans-Medium.ttf"
    "DM-Sans/DMSans-Bold.ttf"
  )

  local filename
  for filename in "${required[@]}"; do
    if [[ ! -f "$BRAND_ROOT/$filename" ]]; then
      die "Required branding file not found: $BRAND_ROOT/$filename"
    fi
  done
}

encode_file_base64() {
  local file_path="$1"
  base64 < "$file_path" | tr -d '\n'
}

strip_existing_brand_blocks() {
  local index_file="$1"
  local output_file="$2"

  perl -0777 -pe '
    s/<!-- OPENWEBUI_BRAND_HEAD_START -->.*?<!-- OPENWEBUI_BRAND_HEAD_END -->\s*//sg;
    s/<!-- OPENWEBUI_BRAND_BODY_START -->.*?<!-- OPENWEBUI_BRAND_BODY_END -->\s*//sg;
    s/<!-- [A-Z_]+_BRAND_HEAD_START -->.*?<!-- [A-Z_]+_BRAND_HEAD_END -->\s*//sg;
    s/<!-- [A-Z_]+_BRAND_BODY_START -->.*?<!-- [A-Z_]+_BRAND_BODY_END -->\s*//sg;
  ' "$index_file" >"$output_file"
}

strip_existing_css_block() {
  local css_file="$1"
  local output_file="$2"

  if [[ ! -f "$css_file" ]]; then
    : >"$output_file"
    return 0
  fi

  perl -0777 -pe '
    s{/\* OPENWEBUI_BRAND_CSS_START \*/.*?/\* OPENWEBUI_BRAND_CSS_END \*/\s*}{}sg;
    s{/\* [A-Z_]+_BRAND_CSS_START \*/.*?/\* [A-Z_]+_BRAND_CSS_END \*/\s*}{}sg;
  ' "$css_file" >"$output_file"
}

# Only a version marker goes into index.html's <head>; all CSS lives in custom.css.
build_head_block_file() {
  local output_file="$1"

  {
    echo "$HEAD_START"
    echo "<meta name=\"openwebui-brand-version\" content=\"$OPENWEBUI_BRAND_VERSION\">"
    echo "$HEAD_END"
  } >"$output_file"
}

build_css_block_file() {
  local output_file="$1"
  local logo_light_b64
  local logo_dark_b64
  local aura_light_b64
  local aura_dark_b64
  local aeonik_regular_b64
  local aeonik_medium_b64
  local aeonik_bold_b64
  local dm_sans_regular_b64
  local dm_sans_medium_b64
  local dm_sans_bold_b64

  logo_light_b64="$(encode_file_base64 "$BRAND_ROOT/okta-logo-light.svg")"
  logo_dark_b64="$(encode_file_base64 "$BRAND_ROOT/okta-logo-dark.svg")"
  aura_light_b64="$(encode_file_base64 "$BRAND_ROOT/okta-aura-light.svg")"
  aura_dark_b64="$(encode_file_base64 "$BRAND_ROOT/okta-aura-dark.svg")"
  aeonik_regular_b64="$(encode_file_base64 "$BRAND_ROOT/Aeonik/Aeonik-Regular.otf")"
  aeonik_medium_b64="$(encode_file_base64 "$BRAND_ROOT/Aeonik/Aeonik-Medium.otf")"
  aeonik_bold_b64="$(encode_file_base64 "$BRAND_ROOT/Aeonik/Aeonik-Bold.otf")"
  dm_sans_regular_b64="$(encode_file_base64 "$BRAND_ROOT/DM-Sans/DMSans-Regular.ttf")"
  dm_sans_medium_b64="$(encode_file_base64 "$BRAND_ROOT/DM-Sans/DMSans-Medium.ttf")"
  dm_sans_bold_b64="$(encode_file_base64 "$BRAND_ROOT/DM-Sans/DMSans-Bold.ttf")"

  {
    echo "$CSS_START"
    echo "/* openwebui-brand-version: $OPENWEBUI_BRAND_VERSION */"
    echo "/* openwebui-brand-logo-vars */"
    echo ":root {"
    echo "  --okta-logo-light: url('data:image/svg+xml;base64,${logo_light_b64}');"
    echo "  --okta-logo-dark: url('data:image/svg+xml;base64,${logo_dark_b64}');"
    echo "  --okta-aura-light: url('data:image/svg+xml;base64,${aura_light_b64}');"
    echo "  --okta-aura-dark: url('data:image/svg+xml;base64,${aura_dark_b64}');"
    echo "}"
    echo "/* openwebui-brand-fonts */"
    echo "@font-face {"
    echo "  font-family: 'Aeonik';"
    echo "  src: url('data:font/otf;base64,${aeonik_regular_b64}') format('opentype');"
    echo "  font-style: normal;"
    echo "  font-weight: 400;"
    echo "  font-display: swap;"
    echo "}"
    echo "@font-face {"
    echo "  font-family: 'Aeonik';"
    echo "  src: url('data:font/otf;base64,${aeonik_medium_b64}') format('opentype');"
    echo "  font-style: normal;"
    echo "  font-weight: 500;"
    echo "  font-display: swap;"
    echo "}"
    echo "@font-face {"
    echo "  font-family: 'Aeonik';"
    echo "  src: url('data:font/otf;base64,${aeonik_bold_b64}') format('opentype');"
    echo "  font-style: normal;"
    echo "  font-weight: 700;"
    echo "  font-display: swap;"
    echo "}"
    echo "@font-face {"
    echo "  font-family: 'DM Sans';"
    echo "  src: url('data:font/ttf;base64,${dm_sans_regular_b64}') format('truetype');"
    echo "  font-style: normal;"
    echo "  font-weight: 400;"
    echo "  font-display: swap;"
    echo "}"
    echo "@font-face {"
    echo "  font-family: 'DM Sans';"
    echo "  src: url('data:font/ttf;base64,${dm_sans_medium_b64}') format('truetype');"
    echo "  font-style: normal;"
    echo "  font-weight: 500;"
    echo "  font-display: swap;"
    echo "}"
    echo "@font-face {"
    echo "  font-family: 'DM Sans';"
    echo "  src: url('data:font/ttf;base64,${dm_sans_bold_b64}') format('truetype');"
    echo "  font-style: normal;"
    echo "  font-weight: 700;"
    echo "  font-display: swap;"
    echo "}"
    echo "/* openwebui-brand-tokens */"
    cat "$BRAND_ROOT/okta.tokens.css"
    echo "/* openwebui-brand-overrides */"
    cat "$BRAND_ROOT/okta.overrides.css"
    echo "$CSS_END"
  } >"$output_file"
}

build_body_block_file() {
  local output_file="$1"

  {
    echo "$BODY_START"
    echo "<script id=\"openwebui-brand-runtime\">"
    cat "$BRAND_ROOT/okta.runtime.js"
    echo "</script>"
    echo "<script id=\"openwebui-brand-ai-cost\">"
    cat "$BRAND_ROOT/okta.ai-cost.js"
    echo "</script>"
    echo "$BODY_END"
  } >"$output_file"
}

inject_brand_blocks() {
  local stripped_file="$1"
  local head_file="$2"
  local body_file="$3"
  local output_file="$4"

  perl -0777 -e '
    use strict;
    use warnings;

    my ($index_file, $head_file, $body_file) = @ARGV;
    local $/ = undef;

    open my $index_fh, "<", $index_file or die "Cannot open index file: $!";
    my $content = <$index_fh>;
    close $index_fh;

    open my $head_fh, "<", $head_file or die "Cannot open head block file: $!";
    my $head_block = <$head_fh>;
    close $head_fh;

    open my $body_fh, "<", $body_file or die "Cannot open body block file: $!";
    my $body_block = <$body_fh>;
    close $body_fh;

    my $head_inserted = ($content =~ s{</head>}{$head_block\n</head>}i);
    my $body_inserted = ($content =~ s{</body>}{$body_block\n</body>}i);

    die "Missing </head> in index.html\n" unless $head_inserted;
    die "Missing </body> in index.html\n" unless $body_inserted;

    print $content;
  ' "$stripped_file" "$head_file" "$body_file" >"$output_file"
}

count_occurrences() {
  local pattern="$1"
  local target_file="$2"
  local count
  # -e is required: CSS custom-property tokens start with "--" and would otherwise
  # be parsed as grep options.
  count="$(grep -oF -e "$pattern" "$target_file" | wc -l | tr -d ' ')"
  echo "${count:-0}"
}

assert_exactly_once() {
  local target_file="$1"
  shift

  local token
  for token in "$@"; do
    local count
    count="$(count_occurrences "$token" "$target_file")"
    if [[ "$count" != "1" ]]; then
      warn "Expected exactly one occurrence of [$token], found [$count] in $target_file"
      return 1
    fi
  done

  return 0
}

verify_brand_injection() {
  local index_file="$1"
  local css_file="$2"

  assert_exactly_once "$index_file" \
    "$HEAD_START" \
    "$HEAD_END" \
    "$BODY_START" \
    "$BODY_END" \
    "openwebui-brand-version" \
    "id=\"openwebui-brand-runtime\"" \
    "id=\"openwebui-brand-ai-cost\"" || return 1

  if [[ ! -f "$css_file" ]]; then
    warn "Brand stylesheet missing: $css_file"
    return 1
  fi

  # The logo/aura vars are read at runtime via getComputedStyle, and the app.html
  # <link> to this file is what makes the whole brand load — assert the payload.
  assert_exactly_once "$css_file" \
    "$CSS_START" \
    "$CSS_END" \
    "/* openwebui-brand-logo-vars */" \
    "/* openwebui-brand-fonts */" \
    "/* openwebui-brand-tokens */" \
    "/* openwebui-brand-overrides */" \
    "--okta-aura-light:" \
    "--okta-aura-dark:" || return 1

  return 0
}

cleanup_tmp() {
  if [[ -n "${TMP_DIR:-}" && -d "$TMP_DIR" ]]; then
    rm -rf "$TMP_DIR"
  fi
}

main() {
  if ! is_true "$OPENWEBUI_BRAND_ENABLED"; then
    log "Branding disabled (OPENWEBUI_BRAND_ENABLED=$OPENWEBUI_BRAND_ENABLED), skipping"
    exit 0
  fi

  assert_required_assets

  local index_file=""
  if ! index_file="$(locate_index_file)"; then
    if is_true "$OPENWEBUI_BRAND_STRICT"; then
      die "Unable to locate Open WebUI index.html under $OPENWEBUI_ROOT"
    fi
    warn "Unable to locate Open WebUI index.html under $OPENWEBUI_ROOT (strict=false, skipping)"
    exit 0
  fi

  local css_file=""
  if ! css_file="$(locate_custom_css)"; then
    if is_true "$OPENWEBUI_BRAND_STRICT"; then
      die "Unable to locate Open WebUI static dir for custom.css under $OPENWEBUI_ROOT"
    fi
    warn "Unable to locate custom.css under $OPENWEBUI_ROOT (strict=false, skipping)"
    exit 0
  fi

  log "Using index file: $index_file"
  log "Using stylesheet: $css_file"

  if [[ "$MODE" == "verify" ]]; then
    if verify_brand_injection "$index_file" "$css_file"; then
      log "Brand verification passed"
      exit 0
    fi

    if is_true "$OPENWEBUI_BRAND_STRICT"; then
      die "Brand verification failed"
    fi
    warn "Brand verification failed (strict=false)"
    exit 0
  fi

  TMP_DIR="$(mktemp -d)"
  local stripped_file="$TMP_DIR/index.stripped.html"
  local head_file="$TMP_DIR/head.block.html"
  local body_file="$TMP_DIR/body.block.html"
  local patched_file="$TMP_DIR/index.patched.html"
  local css_base_file="$TMP_DIR/custom.base.css"
  local css_block_file="$TMP_DIR/custom.block.css"

  strip_existing_brand_blocks "$index_file" "$stripped_file"
  build_head_block_file "$head_file"
  build_body_block_file "$body_file"
  inject_brand_blocks "$stripped_file" "$head_file" "$body_file" "$patched_file"
  mv "$patched_file" "$index_file"

  # Brand CSS is appended after any upstream content so it wins on equal specificity.
  strip_existing_css_block "$css_file" "$css_base_file"
  build_css_block_file "$css_block_file"
  cat "$css_base_file" "$css_block_file" >"$TMP_DIR/custom.patched.css"
  mv "$TMP_DIR/custom.patched.css" "$css_file"

  if ! verify_brand_injection "$index_file" "$css_file"; then
    if is_true "$OPENWEBUI_BRAND_STRICT"; then
      die "Brand injection completed but verification failed"
    fi
    warn "Brand injection verification failed (strict=false)"
    exit 0
  fi

  log "Branding patch applied successfully"
}

trap cleanup_tmp EXIT

main

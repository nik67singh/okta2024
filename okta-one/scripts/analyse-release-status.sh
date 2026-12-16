#!/usr/bin/env bash
set -euo pipefail

# Print everything directly. Without this, git opens "less" in a terminal and waits for input.
export GIT_PAGER=cat

DEFAULT_COUNT=5
DEFAULT_ENV="UAT"

usage() {
  echo "Usage: $0 [prefix] [count] [UAT|PROD]"
  echo "  prefix  db, ui, agent or api. Default: none (full release tags v*, whole repo)"
  echo "  count   maximum number of past tags to show. Default: ${DEFAULT_COUNT}"
  echo "  env     UAT (tags with an -rc suffix) or PROD (tags without an -rc suffix). Default: ${DEFAULT_ENV}"
  echo "All arguments are optional. The script identifies each one by its value, so the order does not matter."
  echo "With no arguments in a terminal, the script shows a menu to select the prefix and the environment."
  echo "Example: $0                  (full release, last ${DEFAULT_COUNT} ${DEFAULT_ENV} tags)"
  echo "         $0 PROD             (full release, last ${DEFAULT_COUNT} PROD tags)"
  echo "         $0 ui 5 UAT"
  echo "         $0 db 3 PROD"
}

PREFIX=""
COUNT="$DEFAULT_COUNT"
ENV_NAME="$DEFAULT_ENV"

for arg in "$@"; do
  upper="$(echo "$arg" | tr '[:lower:]' '[:upper:]')"
  case "$upper" in
    -H|--HELP)
      usage
      exit 0
      ;;
    UAT|PROD)
      ENV_NAME="$upper"
      ;;
    *)
      if [[ "$arg" =~ ^[0-9]+$ ]]; then
        COUNT="$arg"
      elif [ -z "$PREFIX" ]; then
        PREFIX="$arg"
      else
        echo "Unexpected argument: '${arg}'"
        usage
        exit 1
      fi
      ;;
  esac
done

# choose <title> <default number> <option>...  Sets CHOICE_INDEX to the selected 0-based option.
choose() {
  local title="$1" default="$2" i reply
  shift 2
  local options=("$@")

  echo "$title" >&2
  for i in "${!options[@]}"; do
    printf '  %d) %s\n' "$((i + 1))" "${options[$i]}" >&2
  done
  while true; do
    read -r -p "Select [${default}]: " reply || exit 1
    reply="${reply:-$default}"
    if [[ "$reply" =~ ^[0-9]+$ ]] && [ "$reply" -ge 1 ] && [ "$reply" -le "${#options[@]}" ]; then
      CHOICE_INDEX=$((reply - 1))
      return
    fi
    echo "Enter a number from 1 to ${#options[@]}." >&2
  done
}

# With no arguments in a terminal, select the prefix and the environment from a menu.
# Without a terminal (pipe or CI), the defaults apply and the script never waits for input.
if [ $# -eq 0 ] && [ -t 0 ] && [ -t 1 ]; then
  choose "Select the release to analyse:" 1 \
    "full release  (v*, whole repo)" \
    "db            (db-v*, db/)" \
    "ui            (ui-v*, frontend/)" \
    "agent         (agent-v*, backend/agent/)" \
    "api           (api-v*, api/)"
  PREFIXES=("" db ui agent api)
  PREFIX="${PREFIXES[$CHOICE_INDEX]}"

  echo >&2
  choose "Select the environment:" 1 \
    "UAT   (tags with an -rc suffix)" \
    "PROD  (tags without an -rc suffix)"
  ENVS=(UAT PROD)
  ENV_NAME="${ENVS[$CHOICE_INDEX]}"
  echo >&2
fi

if ! [[ "$COUNT" =~ ^[1-9][0-9]*$ ]]; then
  echo "Count must be a positive integer: '${COUNT}'"
  usage
  exit 1
fi

# Folder that each tag prefix ships. No prefix means the full release: the whole repo.
case "$PREFIX" in
  "")    SERVICE_PATH="."; TAG_GLOB="v*"; LABEL="full release" ;;
  db)    SERVICE_PATH="db/";            TAG_GLOB="db-v*";    LABEL="$PREFIX" ;;
  ui)    SERVICE_PATH="frontend/";      TAG_GLOB="ui-v*";    LABEL="$PREFIX" ;;
  agent) SERVICE_PATH="backend/agent/"; TAG_GLOB="agent-v*"; LABEL="$PREFIX" ;;
  api)   SERVICE_PATH="api/";           TAG_GLOB="api-v*";   LABEL="$PREFIX" ;;
  *)
    echo "Unknown prefix: '${PREFIX}'"
    usage
    exit 1
    ;;
esac

if [ "$ENV_NAME" = "UAT" ]; then RC_FILTER="rc"; else RC_FILTER="final"; fi

cd "$(git rev-parse --show-toplevel)"

# Sorts newest first by tag/commit creation date.
SORT_KEY="-creatordate"

# Annotated tags store the commit in %(*objectname); lightweight tags use %(objectname)
FORMAT="%(if)%(*objectname)%(then)%(*objectname:short)%(else)%(objectname:short)%(end)%09%(refname:short)%09%(creatordate:short)"

# list_tags <glob> <full-release 0|1> <rc|final> <count>  Prints COMMIT, TAG and DATE rows, newest first.
# UAT tags end in -rcN. PROD tags have no -rc suffix. The full-release glob "v*" must
# not match other tag names. awk reads all input and applies the limit itself, because
# "head" closes the pipe early and pipefail then stops the script.
list_tags() {
  git for-each-ref \
    --sort="$SORT_KEY" \
    --format="$FORMAT" \
    "refs/tags/$1" |
    awk -F '\t' -v full="$2" -v mode="$3" -v limit="$4" '
      full == 1 && $2 !~ /^v[0-9]/ { next }
      mode == "rc"    && $2 !~ /-rc[0-9]+$/ { next }
      mode == "final" && $2 ~ /-rc[0-9]+$/  { next }
      count < limit { print; count++ }'
}

FULL_RELEASE=0
[ -z "$PREFIX" ] && FULL_RELEASE=1

TAGS=$(list_tags "$TAG_GLOB" "$FULL_RELEASE" "$RC_FILTER" "$COUNT")

if [ -z "$TAGS" ]; then
  echo "No ${ENV_NAME} tags found for '${TAG_GLOB}'. Run 'git fetch --tags' and try again."
  exit 0
fi

BRANCH="$(git branch --show-current)"
BRANCH="${BRANCH:-detached HEAD}"
LATEST_TAG="$(awk -F '\t' 'NR == 1 { print $2 }' <<< "$TAGS")"

echo "== Last ${COUNT} ${ENV_NAME} tags for ${LABEL} (${TAG_GLOB})"
if command -v column >/dev/null 2>&1; then
  {
    printf "COMMIT\tTAG\tDATE\n"
    echo "$TAGS"
  } | column -t -s $'\t'
else
  printf "COMMIT\tTAG\tDATE\n"
  echo "$TAGS"
fi

# Directories listed in sharedDirs of ci.yaml. Their code is built into every service image.
SHARED_DIRS=()
while IFS= read -r dir; do
  [ -n "$dir" ] && SHARED_DIRS+=("${dir%/}/")
done < <(awk '
  /^sharedDirs:/ { found = 1; next }
  found && /^[[:space:]]+-[[:space:]]/ { sub(/^[[:space:]]+-[[:space:]]+/, ""); sub(/[[:space:]]*#.*$/, ""); print; next }
  found { exit }' cicd/ci.yaml 2>/dev/null)
if [ "${#SHARED_DIRS[@]}" -eq 0 ]; then
  SHARED_DIRS=("libs/")
fi

# report <title> <tag> <path>...  Shows the commits and the changed files between a tag and HEAD.
# An empty commit list does not mean that the trees match: HEAD can be behind the tag
# (for example after a hotfix tag), so the file diff always runs.
report() {
  local title="$1" ref="$2"
  shift 2
  local commits files uncommitted

  echo
  echo "== ${title}"

  commits=$(git log --oneline "${ref}..HEAD" -- "$@")
  if [ -z "$commits" ]; then
    echo "No commits unique to HEAD."
  else
    echo "Commits ($(echo "$commits" | wc -l | tr -d ' ')):"
    echo "$commits"
  fi

  files=$(git diff --stat=160 "${ref}" HEAD -- "$@")
  echo
  if [ -z "$files" ]; then
    echo "No file differences from ${ref}."
  else
    echo "Files that differ from ${ref}:"
    echo "$files"
  fi

  uncommitted=$(git status --short -- "$@")
  if [ -n "$uncommitted" ]; then
    echo
    echo "Uncommitted changes (not part of the comparison above):"
    echo "$uncommitted"
  fi
}

if [ "$SERVICE_PATH" = "." ]; then
  report "Changes in the whole repo since ${LATEST_TAG} (branch: ${BRANCH})" "$LATEST_TAG" .
else
  report "Changes in ${SERVICE_PATH} since ${LATEST_TAG} (branch: ${BRANCH})" "$LATEST_TAG" "$SERVICE_PATH"
  report "Shared code in ${SHARED_DIRS[*]} since ${LATEST_TAG}" "$LATEST_TAG" "${SHARED_DIRS[@]}"

  # A service tag moves images, not config. cicd/ci.yaml only takes effect on a full v* tag.
  FULL_TAG="$(list_tags "v*" 1 "$RC_FILTER" 1 | awk -F '\t' 'NR == 1 { print $2 }')"
  if [ -n "$FULL_TAG" ]; then
    report "Deploy manifest cicd/ci.yaml since the latest full ${ENV_NAME} release ${FULL_TAG}" "$FULL_TAG" cicd/ci.yaml
  else
    echo
    echo "== Deploy manifest cicd/ci.yaml"
    echo "No full ${ENV_NAME} release tag (v*) found to compare with."
  fi
fi

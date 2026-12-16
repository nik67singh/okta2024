#!/usr/bin/env bash
# Concurrent flood test — HR / IT / Travel chatbot
#
# Fires N parallel curl requests to a single endpoint and reports
# latency, HTTP status distribution, and cost estimate.
#
# Usage:
#   bash run_flood_curl.sh [concurrency] [total_requests]
#
# Examples:
#   bash run_flood_curl.sh 100 100     # 100 concurrent, 100 total
#   bash run_flood_curl.sh 200 500     # 200 concurrent, 500 total (batched)
#   bash run_flood_curl.sh 500 1000    # 500 concurrent, 1000 total (2 batches)

# ── UPDATE THESE EACH SESSION ─────────────────────────────────────────────────
THREAD_ID="019dd5e4-6397-7132-8bb8-d994c59094ee"
SESSION="eyJzaWQiOiAiMDIxM2ZjMjctN2JiNi00MmQxLWFlOWEtZTI4YTVjODZjZDFhIn0.b7a1ed089898baffe832c855e2b4510c7ac502bd4183eb0b43f109b5a9a2f912"
# ──────────────────────────────────────────────────────────────────────────────

CONCURRENCY=${1:-100}
TOTAL=${2:-100}
BASE_URL="https://okta-one-dev.atko.ai"
TMPDIR_RESULTS="/tmp/flood_results_$$"
mkdir -p "$TMPDIR_RESULTS"

# Question bank — HR, Expense, IT (60 questions, randomized per request)
HR_QUESTIONS=(
  "How many PTO days do I get per year?"
  "How do I request time off in the system?"
  "What is the bereavement leave policy?"
  "How does PTO accrual work for part-time employees?"
  "Can I carry over unused PTO to next year?"
  "What is the parental leave policy for new parents?"
  "How do I request a leave of absence?"
  "What happens to my PTO if I resign?"
  "How do I enroll in health insurance benefits?"
  "When is the open enrollment period for benefits?"
  "Can I change my benefits outside of open enrollment?"
  "How does the 401k matching work?"
  "What is the performance review cycle?"
  "How do I set up goals in the performance management system?"
  "What is a performance improvement plan and how does it work?"
  "How do I refer a candidate for an open position?"
  "What is the employee referral bonus?"
  "How do I update my direct deposit information?"
  "When is payroll processed each month?"
  "How do I access my pay stubs?"
)

EXPENSE_QUESTIONS=(
  "What is the daily meal per diem for domestic travel?"
  "What is the hotel limit per night for travel in New York?"
  "Do I need receipts for expenses under 25 dollars?"
  "How do I submit an expense report?"
  "How long does expense reimbursement take?"
  "Can I expense a home office chair or desk?"
  "What is the policy for expensing client entertainment?"
  "Can I fly business class for international flights?"
  "What is the mileage reimbursement rate for using my personal car?"
  "How do I get a corporate credit card?"
  "What is the spending limit on the corporate card?"
  "Can I expense a team lunch and what is the per-person limit?"
  "What expenses require manager approval before I spend?"
  "Can contractors submit expense reports the same way as employees?"
  "What happens if my expense report is rejected?"
  "Is Uber and Lyft reimbursable for client visits?"
  "What is the policy for expensing conference registration fees?"
  "Can I book business class if the flight is over 6 hours?"
  "What is the per diem rate for international travel in London?"
  "How far in advance do I need to book travel to stay within policy?"
)

IT_QUESTIONS=(
  "How do I reset my Okta password?"
  "My laptop is running slow — how do I get IT support?"
  "How do I request access to a new application?"
  "How do I connect to the VPN from home?"
  "What software can I install on my work laptop without IT approval?"
  "How do I set up my work email on my personal phone?"
  "My Okta MFA is not working — what do I do?"
  "How do I request a new monitor or keyboard?"
  "What do I do if I lose my work laptop?"
  "How do I get access to the shared drive?"
  "How do I report a phishing email?"
  "What is the policy on using personal USB drives on work computers?"
  "How do I get a software license for Adobe or Microsoft Office?"
  "Is it allowed to use ChatGPT or other AI tools for work?"
  "How do I set up Slack on a new device?"
  "What is the process for onboarding a new contractor to our systems?"
  "How do I request admin rights on my laptop?"
  "Can I use my work laptop for personal use after hours?"
  "What is the acceptable use policy for company devices?"
  "How do I escalate an IT ticket that has been open for a week?"
)

# Merge all into one pool
MESSAGES=("${HR_QUESTIONS[@]}" "${EXPENSE_QUESTIONS[@]}" "${IT_QUESTIONS[@]}")
MSG_COUNT=${#MESSAGES[@]}

# Cost baseline from LangSmith: $0.00183 per request
COST_PER_REQ="0.00183"

# macOS-compatible millisecond timestamp (date +%s%3N is Linux-only)
ms() { python3 -c "import time; print(int(time.time() * 1000))"; }

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  FLOOD TEST"
echo "  Target      : $BASE_URL (new thread per request)"
echo "  Concurrency : $CONCURRENCY parallel workers"
echo "  Total reqs  : $TOTAL"
echo "  Batches     : $(( (TOTAL + CONCURRENCY - 1) / CONCURRENCY ))"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# ── Single request worker ─────────────────────────────────────────────────────
fire_one() {
  local idx=$1
  local msg="${MESSAGES[$((RANDOM % MSG_COUNT))]}"
  local out="$TMPDIR_RESULTS/${idx}.txt"
  local body_out="$TMPDIR_RESULTS/${idx}_body.txt"

  START_MS=$(ms)

  HTTP=$(curl -s -o "$body_out" -w "%{http_code}" \
    --max-time 60 \
    -H 'accept: text/x-component' \
    -H 'content-type: text/plain;charset=UTF-8' \
    -H 'next-action: 403fe6a8289f350ffd93820720ba57f5dd3b08e00d' \
    -H 'next-router-state-tree: %5B%22%22%2C%7B%22children%22%3A%5B%22(dashboard)%22%2C%7B%22children%22%3A%5B%22__PAGE__%22%2C%7B%7D%2Cnull%2Cnull%5D%7D%2Cnull%2Cnull%5D%7D%2Cnull%2Cnull%2Ctrue%5D' \
    -H "origin: ${BASE_URL}" \
    -H "referer: ${BASE_URL}/" \
    -b "okta1_session=${SESSION}" \
    --data-raw "[\"${msg}\"]" \
    "${BASE_URL}/")

  END_MS=$(ms)
  ELAPSED=$(( END_MS - START_MS ))

  # Save status + latency + question for the report
  printf '%s %s %s\n' "$HTTP" "$ELAPSED" "$msg" > "$out"
}

export -f fire_one ms
export TMPDIR_RESULTS BASE_URL SESSION MSG_COUNT
export MESSAGES
export -a MESSAGES

# ── Fire in batches of $CONCURRENCY ──────────────────────────────────────────
SUITE_START=$(ms)
SENT=0
BATCH=0

while [ $SENT -lt $TOTAL ]; do
  BATCH=$((BATCH + 1))
  BATCH_SIZE=$(( TOTAL - SENT ))
  [ $BATCH_SIZE -gt $CONCURRENCY ] && BATCH_SIZE=$CONCURRENCY

  echo ""
  echo "  Batch ${BATCH}: firing ${BATCH_SIZE} requests concurrently..."

  BATCH_START=$(ms)

  PIDS=()
  for i in $(seq $SENT $(( SENT + BATCH_SIZE - 1 ))); do
    fire_one "$i" &
    PIDS+=($!)
  done

  # Wait for all workers in this batch
  for pid in "${PIDS[@]}"; do
    wait "$pid"
  done

  BATCH_END=$(ms)
  BATCH_MS=$(( BATCH_END - BATCH_START ))
  echo "  Batch ${BATCH} done in ${BATCH_MS}ms"

  SENT=$(( SENT + BATCH_SIZE ))
done

SUITE_END=$(ms)
TOTAL_MS=$(( SUITE_END - SUITE_START ))

# ── Collect results ───────────────────────────────────────────────────────────
S200=0; S307=0; S429=0; S404=0; S500=0; S000=0; SOTHER=0
LATENCIES=()

for f in "$TMPDIR_RESULTS"/*.txt; do
  [ -f "$f" ] || continue
  read -r code ms _rest < "$f"
  LATENCIES+=("$ms")
  case "$code" in
    200) S200=$((S200+1)) ;;
    307) S307=$((S307+1)) ;;
    429) S429=$((S429+1)) ;;
    404) S404=$((S404+1)) ;;
    5*)  S500=$((S500+1)) ;;
    000) S000=$((S000+1)) ;;
    *)   SOTHER=$((SOTHER+1)) ;;
  esac
done

# ── Latency stats (pure bash sort + awk) ─────────────────────────────────────
SORTED=($(printf '%s\n' "${LATENCIES[@]}" | sort -n))
N=${#SORTED[@]}

if [ $N -gt 0 ]; then
  MIN=${SORTED[0]}
  MAX=${SORTED[$((N-1))]}
  P50=${SORTED[$(( N * 50 / 100 ))]}
  P95=${SORTED[$(( N * 95 / 100 ))]}
  P99=${SORTED[$(( N * 99 / 100 ))]}
  SUM=0
  for v in "${SORTED[@]}"; do SUM=$((SUM + v)); done
  AVG=$((SUM / N))
else
  MIN=0; MAX=0; P50=0; P95=0; P99=0; AVG=0
fi

# ── Cost estimate ─────────────────────────────────────────────────────────────
EST_COST=$(awk "BEGIN { printf \"%.4f\", ${S200} * ${COST_PER_REQ} }")
RPS=$(awk "BEGIN { printf \"%.1f\", ${TOTAL} / (${TOTAL_MS} / 1000.0) }")
HOURLY_COST=$(awk "BEGIN { printf \"%.2f\", ${RPS} * 3600 * ${COST_PER_REQ} }")

# ── Report ────────────────────────────────────────────────────────────────────
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  RESULTS"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "  Requests"
echo "    Total sent    : $TOTAL"
echo "    HTTP 200 OK   : $S200"
echo "    HTTP 307 redir: $S307  ← session cookie expired?"
echo "    HTTP 404      : $S404"
echo "    HTTP 429      : $S429  ← rate limited (good)"
echo "    HTTP 5xx      : $S500"
echo "    Timeout/0     : $S000  ← thread create failed or timeout"
echo "    Other         : $SOTHER"
echo ""
echo "  Latency (ms)"
echo "    Min   : ${MIN}ms"
echo "    Avg   : ${AVG}ms"
echo "    P50   : ${P50}ms"
echo "    P95   : ${P95}ms"
echo "    P99   : ${P99}ms"
echo "    Max   : ${MAX}ms"
echo ""
echo "  Throughput"
echo "    Wall time     : ${TOTAL_MS}ms"
echo "    Effective rps : ${RPS} req/s"
echo ""
echo "  Cost estimate (at \$${COST_PER_REQ}/req)"
echo "    This run      : \$${EST_COST}"
echo "    At this rps   : \$${HOURLY_COST}/hour"
echo ""

# Rate limit check
if [ $S429 -gt 0 ]; then
  PCT=$(awk "BEGIN { printf \"%.0f\", ${S429} * 100.0 / ${TOTAL} }")
  echo "  RATE LIMIT: ${S429}/${TOTAL} requests blocked (${PCT}%)"
elif [ $S200 -eq $TOTAL ]; then
  echo "  WARNING: 0 rate limits hit — all ${TOTAL} requests passed through"
  echo "           At this rps the hourly cost would be: \$${HOURLY_COST}/hour"
fi

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# ── Per-request response log ──────────────────────────────────────────────────
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  PER-REQUEST LOG"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

for f in $(ls -v "$TMPDIR_RESULTS"/*.txt 2>/dev/null); do
  [ -f "$f" ] || continue
  idx=$(basename "$f" .txt)
  read -r code elapsed question < "$f"
  body_file="$TMPDIR_RESULTS/${idx}_body.txt"
  body=""
  [ -f "$body_file" ] && body=$(cat "$body_file")

  echo ""
  echo "  [${idx}] HTTP=${code} | ${elapsed}ms"
  echo "  Q: ${question}"
  echo "  A: $(printf '%s' "$body" | head -c 600)"
  echo ""
done

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

rm -rf "$TMPDIR_RESULTS"

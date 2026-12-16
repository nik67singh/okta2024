#!/usr/bin/env bash
# ── AWS ACCOUNT DATA ─────────────────────────────────────────────────────
AWS_PROFILE=okta-bt-ia-devprod-cicd
AWS_REGION=us-west-2

# ── Helper Functions ──────────────────────────────────────────────────────────
info()    { echo -e "${CYAN}ℹ  $*${NC}"; }
success() { echo -e "${GREEN}✅ $*${NC}"; }
warn()    { echo -e "${YELLOW}⚠️  $*${NC}"; }
error()   { echo -e "${RED}❌ $*${NC}"; exit 1; }

# ── Step 1: AWS SSO Login ─────────────────────────────────────────────────────
echo ""
info "Logging in via AWS SSO  (profile: ${AWS_PROFILE}, region: ${AWS_REGION})"
echo ""

if aws sts get-caller-identity --profile "${AWS_PROFILE}" &>/dev/null; then
    success "Already authenticated — SSO session still valid."
else
    info "Opening browser for SSO login..."
    aws sso login --profile "${AWS_PROFILE}"
fi

# ── Step 2: Verify Credentials ───────────────────────────────────────────────
echo "Verifying AWS credentials..."

IDENTITY=$(aws sts get-caller-identity --profile "${AWS_PROFILE}" --output json 2>&1) \
    || error "Failed to verify credentials. Please check your profile name and try again."

ACCOUNT=$(echo "${IDENTITY}" | python3 -c "import sys,json; print(json.load(sys.stdin)['Account'])" 2>/dev/null || echo "unknown")
ARN=$(echo "${IDENTITY}" | python3 -c "import sys,json; print(json.load(sys.stdin)['Arn'])" 2>/dev/null || echo "unknown")

success "Authenticated successfully"
echo "    Account : ${ACCOUNT}"
echo "    ARN     : ${ARN}"
echo "    Profile : ${AWS_PROFILE}"
echo "    Region  : ${AWS_REGION}"

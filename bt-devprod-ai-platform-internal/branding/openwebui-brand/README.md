# OpenWebUI brand assets (DPE-647)

Copied from `atko-bt/litellm-infra` for the internal branded image
(`docker/openwebui-brand/Dockerfile`).

## Fonts

- **Aeonik** (`.otf`) — Okta licensed type. Redistribution is the same
  internal-account use as the genai image; do not publish these files
  outside Okta.
- **DM Sans** (`.ttf`) — SIL Open Font License.

The patch script embeds Regular/Medium/Bold of each family as base64
`@font-face` rules. Extra cuts in these directories are unused at build
time and are kept so the tree matches genai.

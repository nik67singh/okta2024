import createNextIntlPlugin from "next-intl/plugin";

const withNextIntl = createNextIntlPlugin();

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  // Compile shared TS libs. Studio's build context is Studio/ and can't
  // reach repo-root libs/ or npm_libs/, so each lib is vendored into
  // Studio/vendor/ at build time by the platform pipeline's stage-shared-libs
  // step (driven by Studio/cicd/ci.yaml `stageLibs`) and path-aliased in
  // tsconfig.json (with a repo-root fallback for local dev).
  // @okta-one/feature-flags is server-side only; @okta-one/conversation is
  // client UI, transpiled the same way since Next needs it either way.
  transpilePackages: ["@okta-one/feature-flags", "@okta-one/conversation"],
  trailingSlash: false,
  devIndicators: false,
  typescript: {
    ignoreBuildErrors: true,
  },
};

export default withNextIntl(nextConfig);

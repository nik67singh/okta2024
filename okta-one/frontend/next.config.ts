import path from 'node:path';
import type { NextConfig } from 'next';

const isDev = process.env.NODE_ENV === 'development';

const nextConfig: NextConfig = {
  reactCompiler: true,
  output: 'standalone',
  allowedDevOrigins: ['127.0.0.1'],
  // Compile the shared TS flag client imported from
  // libs/typescript/feature-flags (outside this app root). Server-side only.
  transpilePackages: ['@okta-one/feature-flags'],
  // Required for npm workspaces: tell Next where the monorepo root is so the
  // standalone tracer correctly picks up hoisted node_modules.
  outputFileTracingRoot: path.join(__dirname, '..'),
  // In development only, proxy /api/v1/* from the browser directly to FastAPI.
  // This is useful for debugging without going through a BFF route.
  // In production, Next.js API routes call FastAPI server-side over
  // API_INTERNAL_URL — browser traffic never hits the internal network directly.
  async rewrites() {
    if (!isDev) return [];
    return [
      {
        source: '/api/v1/:path*',
        destination: `${process.env.API_INTERNAL_URL ?? 'http://localhost:8000'}/api/v1/:path*`,
      },
    ];
  },
};

export default nextConfig;

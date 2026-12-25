import type { NextConfig } from "next";

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
];

// This file is read at build time and frozen into the build, so nothing here may depend on the
// environment: the API address and site URL are read at start-up (src/proxy.ts,
// src/shared/config/env.ts), and one Docker image serves staging and production.
const nextConfig: NextConfig = {
  poweredByHeader: false,
  // A self-contained server in .next/standalone for the Docker image (frontend/Dockerfile).
  // Vercel builds its own functions instead.
  output: process.env.VERCEL ? undefined : "standalone",
  experimental: {
    // The /api/v1 proxy (src/proxy.ts) buffers request bodies up to this size and silently cuts
    // off the rest. A little above the API's UPLOAD_MAX_BYTES (10 MB): an oversized upload then
    // still arrives over the limit and is refused as too large (413), not as a damaged image.
    // Raise both together.
    proxyClientMaxBodySize: "11mb",
  },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};

export default nextConfig;

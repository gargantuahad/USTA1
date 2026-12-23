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
  output: "standalone",
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};

export default nextConfig;

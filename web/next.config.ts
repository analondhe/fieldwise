import type { NextConfig } from "next";

// The browser calls /api/* on this origin; Next.js forwards it to the Fieldwise API
// (ADR 0015). With `output: "standalone"` rewrites are fixed at build time, so the
// Docker image receives API_URL as a build argument.
const apiUrl = (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, "");

const nextConfig: NextConfig = {
  output: "standalone",
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiUrl}/:path*` }];
  },
};

export default nextConfig;

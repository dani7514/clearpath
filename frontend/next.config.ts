import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  // A new id on every build: the open app compares it with /version to offer the newer version.
  env: { NEXT_PUBLIC_BUILD_ID: process.env.RENDER_GIT_COMMIT ?? String(Date.now()) },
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
};

export default nextConfig;

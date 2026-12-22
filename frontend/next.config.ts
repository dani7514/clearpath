import { writeFileSync } from "node:fs";
import type { NextConfig } from "next";

// A new id on every build. It is built into the pages and written to /version.json, so an app left open can
// compare the two and offer the newer version.
const BUILD_ID = process.env.RENDER_GIT_COMMIT ?? String(Date.now());
writeFileSync("public/version.json", JSON.stringify({ build: BUILD_ID }));

const nextConfig: NextConfig = {
  // Plain files: served by a static host that never sleeps, so the site opens at once.
  output: "export",
  trailingSlash: true,
  env: { NEXT_PUBLIC_BUILD_ID: BUILD_ID },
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

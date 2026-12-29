import { networkInterfaces } from "node:os";

import type { NextConfig } from "next";

// Other computers on the office network open the dev server by this Mac's address
// (e.g. http://192.168.1.44:3000). Next.js blocks its development scripts for any
// address that isn't localhost unless it is listed here; without them the page never
// becomes interactive (every click reloads the whole page, no loader, slow forms).
// The list is worked out at start-up, so it follows the Mac if its address changes.
// Extra names can be added with DEV_ORIGINS="name1,name2".
const lanAddresses = Object.values(networkInterfaces())
  .flat()
  .filter((net) => net && net.family === "IPv4" && !net.internal)
  .map((net) => net!.address);
const extraOrigins = (process.env.DEV_ORIGINS ?? "")
  .split(",")
  .map((name) => name.trim())
  .filter(Boolean);

const nextConfig: NextConfig = {
  allowedDevOrigins: [...lanAddresses, ...extraOrigins],
  cacheComponents: true,
  partialPrefetching: true,
  // The edited Word file of a tender goes through a Server Action (checkFinalWord); 1 MB is the default
  experimental: { serverActions: { bodySizeLimit: "10mb" } },
  devIndicators: false, // the round "N" button covered the user's name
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

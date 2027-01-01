import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  devIndicators: false,
  turbopack: {
    rules: {
      "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" },
    },
  },
  // The landing page comes later; until then the app starts at the searches.
  async redirects() {
    return [{ source: "/", destination: "/search", permanent: false }];
  },
};

export default nextConfig;

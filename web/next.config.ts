import type { NextConfig } from "next";

const SAMPLES = process.env.NEXT_PUBLIC_DATA === "sample";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  devIndicators: false,
  // Always set, so that the samples can be left out of a service build.
  env: { NEXT_PUBLIC_DATA: SAMPLES ? "sample" : "service" },
  turbopack: {
    rules: {
      "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" },
    },
  },
  // The landing page comes later; until then the app starts at the searches.
  async redirects() {
    return [{ source: "/", destination: "/search", permanent: false }];
  },
  // The service answers under our own address, so its cookies need no other rules.
  async rewrites() {
    return SAMPLES ? [] : [{ source: "/api/:path*", destination: `${process.env.API_ORIGIN ?? "http://localhost:8100"}/api/:path*` }];
  },
};

export default nextConfig;

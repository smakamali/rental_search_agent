import type { NextConfig } from "next";

const SAMPLES = process.env.NEXT_PUBLIC_DATA === "sample";

const nextConfig: NextConfig = {
  distDir: process.env.NEXT_DIST_DIR || ".next", // another one lets two builds stand side by side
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
  // There is nobody to sign in with sample homes.
  async redirects() {
    return !SAMPLES ? [] : ["/", "/account"].map((source) => ({ source, destination: "/search", permanent: false }));
  },
  // The service answers under our own address, so its cookies need no other rules.
  async rewrites() {
    return SAMPLES ? [] : [{ source: "/api/:path*", destination: `${process.env.API_ORIGIN ?? "http://localhost:8100"}/api/:path*` }];
  },
};

export default nextConfig;

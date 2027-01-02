import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    // The screens must not know that the homes are samples. Only make-client does.
    files: ["src/**/*.{ts,tsx}"],
    ignores: ["src/api/make-client.ts", "src/sample/**", "src/testing/**", "src/**/*.test.{ts,tsx}"],
    rules: { "no-restricted-imports": ["error", { patterns: ["@/sample/*", "**/sample/*"] }] },
  },
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    ".next-service/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    "src/api/schema.d.ts", // generated
  ]),
]);

export default eslintConfig;

import { PHASE_DEVELOPMENT_SERVER } from "next/constants.js";

/** @param {string} phase @returns {import("next").NextConfig} */
export default function config(phase) {
  if (phase === PHASE_DEVELOPMENT_SERVER) {
    return {
      devIndicators: false,
      agentRules: false,
      experimental: { agentUpgrade: false, proxyClientMaxBodySize: "220mb" },
      async rewrites() {
        return [{ source: "/api/:path*", destination: "http://127.0.0.1:8000/api/:path*" }];
      },
    };
  }

  // FastAPI serves this export alongside /api, including on the GPU host.
  return { output: "export", distDir: "dist" };
}

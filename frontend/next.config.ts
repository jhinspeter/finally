import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

// Production is a static export served by FastAPI. In development, API calls are
// proxied to a backend running separately (rewrites do not work with `output: "export"`).
export default function config(phase: string): NextConfig {
  if (phase !== PHASE_DEVELOPMENT_SERVER) return { output: "export" };

  const backend = process.env.BACKEND_URL ?? "http://localhost:8000";
  return {
    // Stop `next dev` from writing its own AGENTS.md into the project
    agentRules: false,
    experimental: { agentUpgrade: false },
    compress: false, // compression would buffer the SSE stream
    rewrites: async () => [{ source: "/api/:path*", destination: `${backend}/api/:path*` }],
  };
}

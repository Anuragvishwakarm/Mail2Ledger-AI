import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { NextConfig } from "next";

// The browser only ever talks to this Next.js origin. Requests to /api/* are
// forwarded to the Django backend, so auth cookies are first-party and no
// CORS is needed. BACKEND_URL is read on the server only, from frontend/.env.local
// if you made one, else from backend/.env (one place for all settings). No built-in value.
function backendUrl(): string {
  let value = process.env.BACKEND_URL;
  const backendEnv = join(process.cwd(), "..", "backend", ".env");
  if (!value && existsSync(backendEnv)) {
    for (const line of readFileSync(backendEnv, "utf8").split(/\r?\n/)) {
      const m = /^\s*BACKEND_URL\s*=\s*(.*)$/.exec(line);
      if (m) value = m[1].trim().replace(/^['"]|['"]$/g, "");
    }
  }
  if (!value) {
    throw new Error("BACKEND_URL is not set. Add BACKEND_URL=... to backend/.env (see backend/.env.example).");
  }
  return value.replace(/\/$/, "");
}

const BACKEND_URL = backendUrl();

const isDev = process.env.NODE_ENV !== "production";

// Content-Security-Policy: only our own origin may load scripts, styles, fonts and
// make requests. Next.js needs inline scripts for hydration ('unsafe-inline'),
// and the dev server needs 'unsafe-eval' for fast refresh (dev only).
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self' data:",
  `connect-src 'self'${isDev ? " ws: wss:" : ""}`,
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "object-src 'none'",
].join("; ");

const securityHeaders = [
  { key: "Content-Security-Policy", value: csp },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "same-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const nextConfig: NextConfig = {
  poweredByHeader: false,
  // Django URLs end with "/"; keep them exactly as sent.
  skipTrailingSlashRedirect: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [
      { source: "/api/:path*/", destination: `${BACKEND_URL}/api/:path*/` },
      { source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` },
    ];
  },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};

export default nextConfig;

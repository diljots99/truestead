import path from "node:path";
import type { NextConfig } from "next";

// The Django API. In development the browser reaches it through these same-site rewrites
// (backend-for-frontend, research R10): session and CSRF cookies never leave this origin.
const API_BASE_URL = process.env.API_BASE_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  // Django's allauth URLs end in "/"; Next's default redirect would strip it and loop.
  skipTrailingSlashRedirect: true,
  turbopack: {
    // Design tokens live outside the app, in ../design-system.
    root: path.resolve(__dirname, ".."),
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [
      { source: "/api/v1/:path*", destination: `${API_BASE_URL}/api/v1/:path*` },
      { source: "/accounts/:path*/", destination: `${API_BASE_URL}/accounts/:path*/` },
      { source: "/accounts/:path*", destination: `${API_BASE_URL}/accounts/:path*` },
      // The Django admin (development only) and its static files.
      { source: "/admin", destination: `${API_BASE_URL}/admin/` },
      { source: "/admin/:path*/", destination: `${API_BASE_URL}/admin/:path*/` },
      { source: "/admin/:path*", destination: `${API_BASE_URL}/admin/:path*` },
      { source: "/static/:path*", destination: `${API_BASE_URL}/static/:path*` },
    ];
  },
};

export default nextConfig;

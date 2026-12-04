import type { NextConfig } from "next";

// Sent with every response. The CSP covers framing, plugins, <base> and form targets; a full
// script CSP with nonces is left for Phase 6 hardening.
const securityHeaders = [
  {
    key: "Content-Security-Policy",
    value: "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'",
  },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "same-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const nextConfig: NextConfig = {
  // A self-contained server.js with only the files it needs: a small runtime image.
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  // PayNudge shows no photos, so the image optimizer is off. The Dockerfile then leaves out
  // `sharp` and its 19 MB image library, which only the optimizer loads.
  images: { unoptimized: true },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};

export default nextConfig;

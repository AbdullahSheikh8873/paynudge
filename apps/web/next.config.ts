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
    return [
      { source: "/:path*", headers: securityHeaders },
      // The public invoice page (US-05), the same headers as the API's public view: its URL is
      // the key, so no other site may receive it as a Referer and no search engine may index
      // it. A later rule overrides an earlier one with the same header name.
      {
        source: "/i/:token*",
        headers: [
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "X-Robots-Tag", value: "noindex, nofollow" },
        ],
      },
    ];
  },
};

export default nextConfig;

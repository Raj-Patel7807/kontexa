import type { NextConfig } from "next";

const backendUrl = process.env.BACKEND_URL?.replace(/\/$/, "");

// Sent by every host (Vercel and self-hosted Docker alike).
const securityHeaders = [
    { key: "X-Content-Type-Options", value: "nosniff" },
    { key: "X-Frame-Options", value: "DENY" },
    { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
];

const nextConfig: NextConfig = {
    // Standalone mode is only for self-hosted Docker containers.
    // Never enable on Vercel, as it conflicts with Vercel's internal NFT file tracing.
    ...(process.env.DOCKER_BUILD === "1" ? { output: "standalone" } : {}),
    async headers() {
        return [{ source: "/:path*", headers: securityHeaders }];
    },
    ...(backendUrl
        ? {
              async rewrites() {
                  return [
                      {
                          source: "/api/:path*",
                          destination: `${backendUrl}/api/:path*`,
                      },
                  ];
              },
          }
        : {}),
};

export default nextConfig;

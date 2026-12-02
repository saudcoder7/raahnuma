import type { NextConfig } from "next";

function getApiOrigin(): string {
  const raw =
    process.env.NEXT_PUBLIC_API_BASE_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "http://localhost:8000";
  try {
    return new URL(raw).origin;
  } catch {
    return "http://localhost:8000";
  }
}

const apiOrigin = getApiOrigin();
const authDomain = process.env.NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN
  ? `https://${process.env.NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN}`
  : "https://raahnuma-ba5fa.firebaseapp.com";

const cspDirectives = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline' https://apis.google.com https://accounts.google.com ${authDomain}`,
  "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
  "font-src 'self' data: https://fonts.gstatic.com",
  "img-src 'self' data: https://*.googleusercontent.com",
  `connect-src 'self' ${apiOrigin} http://localhost:8000 http://127.0.0.1:8000 https://identitytoolkit.googleapis.com https://securetoken.googleapis.com https://www.googleapis.com ${authDomain}`,
  `frame-src 'self' ${authDomain} https://*.firebaseapp.com https://accounts.google.com`,
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const nextConfig: NextConfig = {
  images: {
    unoptimized: true,
  },
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "Content-Security-Policy", value: cspDirectives },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=()",
          },
        ],
      },
    ];
  },
};

export default nextConfig;

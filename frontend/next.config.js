/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  output: "standalone",
  // No rewrites: backend access goes through the same-origin server-side proxy
  // route at src/app/api/backend/[...path]/route.ts, which forwards requests to
  // the FastAPI backend over the internal Docker network (http://backend:8000).
  // The backend stays private and NEXT_PUBLIC_API_URL is not required.
};

module.exports = nextConfig;

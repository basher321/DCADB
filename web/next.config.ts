import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  // Self-contained server bundle for the cPanel/Passenger Node app (no shell on the host).
  output: "standalone",
  // Avoid native `sharp` binaries (built on Windows, would not run on the Linux host).
  images: { unoptimized: true },
  // The club's initials are BICTPFC; its page lives at /bitpfc.
  async redirects() {
    return [{ source: "/bictpfc", destination: "/bitpfc", permanent: true }];
  },
};

export default nextConfig;

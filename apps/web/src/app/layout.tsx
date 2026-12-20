import type { Metadata, Viewport } from "next";
import { Analytics } from "@vercel/analytics/next";
import Script from "next/script";
import "./globals.css";

// Cloudflare Web Analytics site token for cosmicsaju.com. It is public by design (it ships in the
// page HTML). The site is DNS-only on Cloudflare (Vercel serves it directly), so Cloudflare's
// auto-install never sees the traffic and the beacon has to be loaded here. Production only, so
// previews and local dev don't count as visits.
const cfBeaconToken = "5b10e6d0c1c045d9865df39c1be4db31";
const loadCfBeacon = process.env.VERCEL_ENV === "production";

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_APP_URL ?? "https://cosmicsaju.com"),
  title: {
    default: "Cosmic Saju — Korean Four Pillars readings",
    template: "%s · Cosmic Saju",
  },
  description:
    "Korean Four Pillars (Saju) readings grounded in classical principles and reviewed by a person before delivery. Start with a free chart snapshot.",
  applicationName: "Cosmic Saju",
  openGraph: {
    title: "Cosmic Saju — Korean Four Pillars readings",
    description:
      "Your Korean birth chart, read properly — then reviewed by a person before it reaches you. Start with a free snapshot.",
    type: "website",
    siteName: "Cosmic Saju",
  },
  // X/Twitter reads `twitter` before it falls back to `openGraph`. `summary_large_image` makes it
  // use the opengraph-image route rather than a small square thumbnail.
  twitter: {
    card: "summary_large_image",
    title: "Cosmic Saju — Korean Four Pillars readings",
    description:
      "Your Korean birth chart, read properly — then reviewed by a person before it reaches you. Start with a free snapshot.",
  },
  robots: { index: true, follow: true },
};

export const viewport: Viewport = {
  themeColor: "#08080d",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        {/* Loaded via <link> rather than next/font so the build has no network dependency. */}
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,400;0,600;0,700;1,400&family=IBM+Plex+Mono:wght@400;500&family=Inter:wght@300;400;500;600&display=swap"
          rel="stylesheet"
        />
      </head>
      <body className="min-h-screen antialiased">
        {children}
        {/* Vercel Web Analytics: cookieless, aggregate page views. Served same-origin
            (`/_vercel/insights/script`), so the CSP's `script-src 'self'` already covers it and no
            `next.config.ts` change is needed — verified against the installed package rather than
            assumed, because a blocked script fails *silently* (see the Google Fonts incident in
            docs/webapp/13-launch-audit.md).

            NOTE: this component returns null on the server and injects its tag in a client effect,
            so it never appears in the page source. Do not "fix" its absence there. */}
        <Analytics />
        {/* Cloudflare Web Analytics: cookieless. Its hosts are allowed in next.config.ts's CSP. */}
        {loadCfBeacon && (
          <Script
            src="https://static.cloudflareinsights.com/beacon.min.js"
            data-cf-beacon={JSON.stringify({ token: cfBeaconToken })}
            strategy="afterInteractive"
          />
        )}
      </body>
    </html>
  );
}

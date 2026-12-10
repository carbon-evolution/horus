import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { headers } from "next/headers";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Horus — Supply-Chain Risk Intelligence",
  description: "Horus: global supply-chain risk intelligence for Semiconductor, AI, and Battery — powered by free and open data.",
};

export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  // Reading the request headers renders every page per request, so Next.js can
  // stamp src/proxy.ts's CSP nonce on its inline scripts (issue #59). The nonce
  // itself is applied by Next from the CSP request header; this read is what
  // opts the tree into dynamic rendering.
  await headers();
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full">
        {children}
      </body>
    </html>
  );
}

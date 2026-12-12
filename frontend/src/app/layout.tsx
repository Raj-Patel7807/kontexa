import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
    variable: "--font-geist-sans",
    subsets: ["latin"],
});

const geistMono = Geist_Mono({
    variable: "--font-geist-mono",
    subsets: ["latin"],
});

const description =
    "Kontexa brings your GitHub repositories and documents into one workspace and answers " +
    "questions about them with citations to the exact source.";

export const metadata: Metadata = {
    // Absolute URLs for social cards; NEXT_PUBLIC_APP_URL is the deployed frontend origin.
    metadataBase: new URL(process.env.NEXT_PUBLIC_APP_URL || "http://localhost:3000"),
    title: {
        default: "Kontexa — Answers from your code and docs, with sources",
        template: "%s · Kontexa",
    },
    description,
    applicationName: "Kontexa",
    openGraph: {
        type: "website",
        siteName: "Kontexa",
        title: "Kontexa — Answers from your code and docs, with sources",
        description,
    },
    twitter: {
        card: "summary_large_image",
        title: "Kontexa — Answers from your code and docs, with sources",
        description,
    },
};

export const viewport: Viewport = {
    themeColor: "#09090b",
    colorScheme: "dark",
};

export default function RootLayout({
    children,
}: Readonly<{
    children: React.ReactNode;
}>) {
    return (
        <html
            lang="en"
            className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
        >
            <body className="min-h-full flex flex-col bg-canvas text-zinc-100">
                {children}
            </body>
        </html>
    );
}

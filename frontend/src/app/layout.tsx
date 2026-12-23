import type { Metadata, Viewport } from "next";
import { IBM_Plex_Mono, IBM_Plex_Sans } from "next/font/google";
import { Providers } from "@/components/providers";
import { BRAND } from "@/lib/brand";
import { DEFAULT_THEME, themeScript } from "@/lib/theme";
import "./globals.css";

const sans = IBM_Plex_Sans({
    variable: "--font-plex-sans",
    subsets: ["latin"],
    weight: ["400", "500", "600"],
});
const mono = IBM_Plex_Mono({
    variable: "--font-plex-mono",
    subsets: ["latin"],
    weight: ["400", "500"],
});

export const metadata: Metadata = {
    metadataBase: new URL(process.env.NEXT_PUBLIC_APP_URL || "http://localhost:3000"),
    title: { default: "Kontexa", template: "%s – Kontexa" },
    description:
        "Understand a GitHub repository, review changes, and let an agent prepare pull requests " +
        "from plans you approve.",
    applicationName: "Kontexa",
};

export const viewport: Viewport = { themeColor: BRAND.canvas, colorScheme: "dark light" };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
    return (
        <html
            lang="en"
            data-theme={DEFAULT_THEME}
            className={`${sans.variable} ${mono.variable} h-full antialiased`}
            suppressHydrationWarning
        >
            <head>
                <script dangerouslySetInnerHTML={{ __html: themeScript }} />
            </head>
            <body className="h-full bg-canvas font-sans text-ink">
                <Providers>{children}</Providers>
            </body>
        </html>
    );
}

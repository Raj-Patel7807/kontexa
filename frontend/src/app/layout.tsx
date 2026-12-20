import type { Metadata, Viewport } from "next";
import { IBM_Plex_Mono, IBM_Plex_Sans } from "next/font/google";
import { Providers } from "@/components/providers";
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

export const viewport: Viewport = {
    themeColor: [
        { media: "(prefers-color-scheme: light)", color: "#f5f6f7" },
        { media: "(prefers-color-scheme: dark)", color: "#0e1012" },
    ],
};

// Runs before the first paint, so the page never flashes in the wrong theme.
const themeScript = `try{var t=localStorage.getItem("kontexa:theme");if(t!=="light"&&t!=="dark")t=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";document.documentElement.dataset.theme=t}catch(e){}`;

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
    return (
        <html
            lang="en"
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

import type { Metadata } from "next";

export const metadata: Metadata = { title: "Context graph" };

export default function Layout({ children }: { children: React.ReactNode }) {
    return children;
}

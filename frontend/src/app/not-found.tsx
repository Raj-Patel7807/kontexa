import type { Metadata } from "next";
import Link from "next/link";
import { StatusScreen } from "@/components/status-screen";

export const metadata: Metadata = { title: "Page not found" };

export default function NotFound() {
    return (
        <StatusScreen
            code="404"
            title="This page doesn't exist"
            message="The link may be broken, or the page may have moved."
            action={
                <Link
                    href="/chat"
                    className="inline-flex h-10 items-center rounded-lg bg-gradient-to-b from-indigo-500 to-indigo-600 px-4 text-sm font-medium text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.18)] transition-shadow hover:shadow-glow"
                >
                    Open your workspace
                </Link>
            }
        />
    );
}

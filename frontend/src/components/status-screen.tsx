import Link from "next/link";
import { Logo } from "@/components/brand/logo";

/** Full-page message for 404s and unexpected errors, in the same style as the auth pages. */
export function StatusScreen({
    code,
    title,
    message,
    action,
}: {
    code: string;
    title: string;
    message: string;
    action?: React.ReactNode;
}) {
    return (
        <main className="relative flex min-h-screen flex-col items-center justify-center overflow-hidden bg-canvas px-6 py-16 text-center text-zinc-100">
            <div
                aria-hidden="true"
                className="pointer-events-none absolute inset-0 bg-grid [mask-image:radial-gradient(ellipse_at_center,black_10%,transparent_60%)]"
            />
            <div
                aria-hidden="true"
                className="pointer-events-none absolute left-1/2 top-[-14rem] h-[30rem] w-[44rem] -translate-x-1/2 rounded-full bg-[radial-gradient(closest-side,rgb(99_102_241/0.22),transparent)]"
            />
            <div className="relative flex max-w-md flex-col items-center animate-slide-up">
                <Link href="/" aria-label="Kontexa home">
                    <Logo size={32} textClassName="text-base" />
                </Link>
                <p className="mt-10 font-mono text-sm text-indigo-300">{code}</p>
                <h1 className="mt-2 text-3xl font-semibold tracking-tight text-gradient">{title}</h1>
                <p className="mt-3 text-sm leading-relaxed text-zinc-400">{message}</p>
                <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
                    {action}
                    <Link
                        href="/"
                        className="inline-flex h-10 items-center rounded-lg border border-white/10 px-4 text-sm text-zinc-300 transition-colors hover:border-white/20 hover:text-white"
                    >
                        Back to home
                    </Link>
                </div>
            </div>
        </main>
    );
}

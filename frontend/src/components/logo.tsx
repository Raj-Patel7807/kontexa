/** The mark: a K whose stem carries a marked line range, like a citation in a code gutter. */
export function LogoMark({ size = 22 }: { size?: number }) {
    return (
        <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
            <rect width="32" height="32" rx="6" fill="var(--ink)" />
            <path
                d="M10 7.5v17M22 8.5 14 16l8 7.5"
                fill="none"
                stroke="var(--canvas)"
                strokeWidth="3.2"
            />
            <path d="M10 12.5v7" stroke="var(--accent)" strokeWidth="3.2" />
        </svg>
    );
}

export function Logo() {
    return (
        <span className="inline-flex items-center gap-2.5 text-[15px] font-semibold">
            <LogoMark />
            Kontexa
        </span>
    );
}

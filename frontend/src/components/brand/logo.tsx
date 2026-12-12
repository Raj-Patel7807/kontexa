import * as React from "react";

/** Brand colours, shared with the generated icons and social images. */
export const BRAND = {
    name: "Kontexa",
    tagline: "Answers from your code and docs, with sources.",
    gradient: ["#818cf8", "#6366f1", "#7c3aed"] as const,
    canvas: "#09090b",
};

/**
 * The Kontexa mark: a "K" drawn as a small context graph. The stem is the source, and the arms
 * connect a central node to two related nodes.
 */
export function LogoMark({ size = 28, className }: { size?: number; className?: string }) {
    const id = React.useId().replace(/:/g, "");
    return (
        <svg
            width={size}
            height={size}
            viewBox="0 0 32 32"
            aria-hidden="true"
            focusable="false"
            className={className}
        >
            <defs>
                <linearGradient id={`${id}-fill`} x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse">
                    <stop offset="0" stopColor={BRAND.gradient[0]} />
                    <stop offset="0.55" stopColor={BRAND.gradient[1]} />
                    <stop offset="1" stopColor={BRAND.gradient[2]} />
                </linearGradient>
                <linearGradient id={`${id}-shine`} x1="0" y1="0" x2="0" y2="32" gradientUnits="userSpaceOnUse">
                    <stop offset="0" stopColor="#fff" stopOpacity="0.28" />
                    <stop offset="0.5" stopColor="#fff" stopOpacity="0" />
                </linearGradient>
            </defs>
            <rect width="32" height="32" rx="9" fill={`url(#${id}-fill)`} />
            <rect
                x="0.5"
                y="0.5"
                width="31"
                height="31"
                rx="8.5"
                fill={`url(#${id}-shine)`}
                stroke="#fff"
                strokeOpacity="0.18"
            />
            <path d="M10.5 8.5v15" stroke="#fff" strokeWidth="3.2" strokeLinecap="round" />
            <path
                d="M21.5 9.5 15 16l6.5 6.5"
                fill="none"
                stroke="#fff"
                strokeOpacity="0.85"
                strokeWidth="2.4"
                strokeLinecap="round"
                strokeLinejoin="round"
            />
            <circle cx="15" cy="16" r="2.7" fill="#fff" />
            <circle cx="21.5" cy="9.5" r="2.3" fill="#fff" />
            <circle cx="21.5" cy="22.5" r="2.3" fill="#fff" />
        </svg>
    );
}

/** Mark plus wordmark. */
export function Logo({
    size = 28,
    className = "",
    textClassName = "text-[15px]",
}: {
    size?: number;
    className?: string;
    textClassName?: string;
}) {
    return (
        <span className={`inline-flex items-center gap-2.5 ${className}`}>
            <LogoMark size={size} className="shrink-0 drop-shadow-[0_4px_12px_rgb(99_102_241/0.35)]" />
            <span className={`font-semibold tracking-tight text-white ${textClassName}`}>{BRAND.name}</span>
        </span>
    );
}

/** The mark as a standalone SVG string, for generated images (favicon, social cards). */
export function logoSvg(size: number): string {
    const [a, b, c] = BRAND.gradient;
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 32 32"><defs><linearGradient id="f" x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="${a}"/><stop offset=".55" stop-color="${b}"/><stop offset="1" stop-color="${c}"/></linearGradient><linearGradient id="s" x1="0" y1="0" x2="0" y2="32" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#fff" stop-opacity=".28"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/></linearGradient></defs><rect width="32" height="32" rx="9" fill="url(#f)"/><rect x=".5" y=".5" width="31" height="31" rx="8.5" fill="url(#s)" stroke="#fff" stroke-opacity=".18"/><path d="M10.5 8.5v15" stroke="#fff" stroke-width="3.2" stroke-linecap="round"/><path d="M21.5 9.5 15 16l6.5 6.5" fill="none" stroke="#fff" stroke-opacity=".85" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/><circle cx="15" cy="16" r="2.7" fill="#fff"/><circle cx="21.5" cy="9.5" r="2.3" fill="#fff"/><circle cx="21.5" cy="22.5" r="2.3" fill="#fff"/></svg>`;
}

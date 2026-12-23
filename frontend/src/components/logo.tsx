import { BRAND, MARK } from "@/lib/brand";
import { cx } from "@/lib/format";

/**
 * The mark. Bare, it follows the theme (ink from `currentColor`, the hub in the accent colour);
 * on its tile it uses the fixed brand colours, as the favicon does.
 */
export function LogoMark({
    size = 22,
    tile = false,
    className,
}: {
    size?: number;
    tile?: boolean;
    className?: string;
}) {
    const { viewBox: v, stem, hub, node, leg, edgeWidth, legWidth } = MARK;
    const ink = tile ? BRAND.ink : "currentColor";
    return (
        <svg
            width={size}
            height={size}
            viewBox={`0 0 ${v} ${v}`}
            aria-hidden="true"
            className={cx("shrink-0", className)}
        >
            {tile && <rect width={v} height={v} rx={MARK.tile.rx} fill={MARK.tile.fill} />}
            <rect {...stem} fill={ink} />
            <path
                d={`M${hub.cx} ${hub.cy}L${node.cx} ${node.cy}`}
                stroke={ink}
                strokeWidth={edgeWidth}
                strokeLinecap="round"
            />
            <path
                d={`M${hub.cx} ${hub.cy}L${leg.x} ${leg.y}`}
                stroke={ink}
                strokeWidth={legWidth}
                strokeLinecap="round"
            />
            <circle {...node} fill={ink} />
            <circle
                {...hub}
                fill={tile ? BRAND.accent : "var(--accent)"}
                className="brand-hub"
            />
        </svg>
    );
}

/** Mark and wordmark, as used in navigation and on the sign-in pages. */
export function Logo({ size = 22 }: { size?: number }) {
    return (
        <span className="inline-flex items-center gap-2 text-ink">
            <LogoMark size={size} />
            <span className="text-[15px] font-semibold tracking-[-0.015em]">Kontexa</span>
        </span>
    );
}

/** Full-area placeholder while the session loads: the mark with a breathing hub. */
export function BrandLoader({ label = "Loading Kontexa" }: { label?: string }) {
    return (
        <div className="flex h-full items-center justify-center text-ink" role="status">
            <LogoMark size={40} className="brand-loading" />
            <span className="sr-only">{label}</span>
        </div>
    );
}

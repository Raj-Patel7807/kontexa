import * as React from "react";
import Link from "next/link";
import { LoaderCircle } from "lucide-react";
import { cx } from "@/lib/format";

type Variant = "primary" | "secondary" | "ghost" | "danger";
type Size = "sm" | "md";

const VARIANTS: Record<Variant, string> = {
    primary: "bg-ink text-canvas hover:opacity-85",
    secondary: "border border-line-strong bg-surface text-ink hover:border-ink",
    ghost: "text-muted hover:bg-sunken hover:text-ink",
    danger: "border border-bad/50 bg-surface text-bad hover:bg-bad-soft",
};
const SIZES: Record<Size, string> = {
    sm: "h-7 gap-1.5 px-2.5 text-[13px]",
    md: "h-9 gap-2 px-3.5 text-sm",
};

function classes(variant: Variant, size: Size, className?: string) {
    return cx(
        "inline-flex shrink-0 items-center justify-center whitespace-nowrap rounded-md font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-45",
        VARIANTS[variant],
        SIZES[size],
        className,
    );
}

interface Style {
    variant?: Variant;
    size?: Size;
}

export function Button({
    variant = "secondary",
    size = "md",
    busy = false,
    className,
    children,
    disabled,
    type = "button",
    ...props
}: React.ComponentProps<"button"> & Style & { busy?: boolean }) {
    return (
        <button
            type={type}
            disabled={disabled || busy}
            aria-busy={busy || undefined}
            className={classes(variant, size, className)}
            {...props}
        >
            {busy && <LoaderCircle size={15} className="animate-spin" />}
            {children}
        </button>
    );
}

export function ButtonLink({
    variant = "secondary",
    size = "md",
    className,
    ...props
}: React.ComponentProps<typeof Link> & Style) {
    return <Link className={classes(variant, size, className)} {...props} />;
}

/** Icon-only button with a name for assistive technology and a tooltip. */
export function IconButton({
    label,
    className,
    ...props
}: React.ComponentProps<"button"> & { label: string }) {
    return (
        <button
            type="button"
            aria-label={label}
            title={label}
            className={cx(
                "inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md text-muted transition-colors hover:bg-sunken hover:text-ink disabled:cursor-not-allowed disabled:opacity-45",
                className,
            )}
            {...props}
        />
    );
}

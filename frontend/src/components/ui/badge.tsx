import * as React from "react";

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
    variant?: "default" | "success" | "warning" | "danger" | "info" | "outline";
}

export function Badge({
    className = "",
    variant = "default",
    children,
    ...props
}: BadgeProps) {
    const variantStyles = {
        default: "bg-white/[0.04] text-zinc-300 border-white/10",
        success: "bg-emerald-500/10 text-emerald-300 border-emerald-500/20",
        warning: "bg-amber-500/10 text-amber-300 border-amber-500/20",
        danger: "bg-rose-500/10 text-rose-300 border-rose-500/20",
        info: "bg-indigo-500/10 text-indigo-300 border-indigo-500/25",
        outline: "bg-transparent text-zinc-300 border-white/15",
    };

    return (
        <span
            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium border select-none whitespace-nowrap ${variantStyles[variant]} ${className}`}
            {...props}
        >
            {children}
        </span>
    );
}

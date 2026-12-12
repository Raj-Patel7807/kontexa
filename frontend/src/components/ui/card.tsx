import * as React from "react";

export interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
    /** Lift the border and background on hover, for clickable cards. */
    interactive?: boolean;
}

/** Raised surface with a hairline border, used to group related content. */
export function Card({ className = "", interactive = false, ...props }: CardProps) {
    return (
        <div
            className={`rounded-xl border border-white/[0.07] bg-surface/80 shadow-card ${
                interactive ? "transition-[border-color,background-color,transform] duration-150 hover:-translate-y-px hover:border-white/15 hover:bg-raised/80" : ""
            } ${className}`}
            {...props}
        />
    );
}

/** Keyboard key hint, e.g. <Kbd>⌘K</Kbd>. */
export function Kbd({ className = "", ...props }: React.HTMLAttributes<HTMLElement>) {
    return (
        <kbd
            className={`inline-flex h-5 min-w-5 items-center justify-center rounded border border-white/10 bg-white/[0.04] px-1 font-sans text-[11px] font-medium text-zinc-400 ${className}`}
            {...props}
        />
    );
}

import * as React from "react";

export interface AlertProps {
    variant?: "error" | "success" | "info";
    children: React.ReactNode;
    onRetry?: () => void;
    onDismiss?: () => void;
    className?: string;
}

/** Inline message. Errors are announced immediately; other messages politely. */
export function Alert({ variant = "error", children, onRetry, onDismiss, className = "" }: AlertProps) {
    const styles = {
        error: "border-rose-500/25 bg-rose-500/[0.08] text-rose-200",
        success: "border-emerald-500/25 bg-emerald-500/[0.08] text-emerald-200",
        info: "border-white/10 bg-white/[0.03] text-zinc-300",
    }[variant];
    return (
        <div
            role={variant === "error" ? "alert" : "status"}
            className={`flex items-start justify-between gap-3 rounded-lg border px-3.5 py-2.5 text-sm animate-slide-up ${styles} ${className}`}
        >
            <div className="min-w-0 break-words">{children}</div>
            <div className="flex shrink-0 gap-2">
                {onRetry && (
                    <button type="button" onClick={onRetry} className="font-medium underline-offset-2 hover:underline">
                        Retry
                    </button>
                )}
                {onDismiss && (
                    <button
                        type="button"
                        onClick={onDismiss}
                        aria-label="Dismiss message"
                        className="opacity-70 hover:opacity-100"
                    >
                        ✕
                    </button>
                )}
            </div>
        </div>
    );
}

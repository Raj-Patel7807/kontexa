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
        error: "border-rose-900/70 bg-rose-950/40 text-rose-200",
        success: "border-emerald-900/70 bg-emerald-950/40 text-emerald-200",
        info: "border-zinc-800 bg-zinc-900/60 text-zinc-300",
    }[variant];
    return (
        <div
            role={variant === "error" ? "alert" : "status"}
            className={`flex items-start justify-between gap-3 rounded-lg border px-3 py-2 text-sm ${styles} ${className}`}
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

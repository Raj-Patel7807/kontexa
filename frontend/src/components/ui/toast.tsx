import * as React from "react";

export interface ToastProps {
    message: string;
    variant?: "info" | "success" | "error";
    onDismiss?: () => void;
}

/**
 * Accessible status toast notification.
 */
export function Toast({ message, variant = "info", onDismiss }: ToastProps) {
    const styles = {
        info: "bg-zinc-900 border-zinc-700 text-zinc-200",
        success: "bg-emerald-950/90 border-emerald-800 text-emerald-200",
        error: "bg-red-950/90 border-red-800 text-red-200",
    }[variant];

    return (
        <div
            role="status"
            aria-live="polite"
            className={`fixed bottom-4 right-4 z-50 flex items-center gap-3 px-4 py-3 rounded-lg border shadow-lg text-xs font-medium ${styles}`}
        >
            <span>{message}</span>
            {onDismiss && (
                <button
                    type="button"
                    onClick={onDismiss}
                    className="text-zinc-400 hover:text-white"
                    aria-label="Dismiss notification"
                >
                    ✕
                </button>
            )}
        </div>
    );
}

"use client";

import * as React from "react";
import { X } from "lucide-react";
import { cx } from "@/lib/format";

type Tone = "ok" | "bad";
interface Toast {
    id: number;
    message: string;
    tone: Tone;
}

const ToastContext = React.createContext<(message: string, tone?: Tone) => void>(() => {});

/** Show a short message: `toast("Saved")` or `toast("Could not save", "bad")`. */
export const useToast = () => React.useContext(ToastContext);

export function ToastProvider({ children }: { children: React.ReactNode }) {
    const [toasts, setToasts] = React.useState<Toast[]>([]);
    const nextId = React.useRef(0);
    const remove = React.useCallback(
        (id: number) => setToasts((all) => all.filter((t) => t.id !== id)),
        [],
    );
    const show = React.useCallback(
        (message: string, tone: Tone = "ok") => {
            const id = nextId.current++;
            setToasts((all) => [...all.slice(-2), { id, message, tone }]);
            window.setTimeout(() => remove(id), tone === "bad" ? 8000 : 4000);
        },
        [remove],
    );
    return (
        <ToastContext.Provider value={show}>
            {children}
            <div
                className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2"
                role="status"
                aria-live="polite"
            >
                {toasts.map((toast) => (
                    <div
                        key={toast.id}
                        className={cx(
                            "pointer-events-auto flex animate-appear items-start gap-3 rounded-md border border-l-4 bg-surface py-2.5 pl-3 pr-2 text-sm shadow-lg shadow-black/10",
                            toast.tone === "bad" ? "border-l-bad" : "border-l-ink",
                        )}
                    >
                        <span className="min-w-0 flex-1 break-words">{toast.message}</span>
                        <button
                            type="button"
                            onClick={() => remove(toast.id)}
                            aria-label="Dismiss"
                            className="rounded-sm p-0.5 text-faint hover:text-ink"
                        >
                            <X size={15} />
                        </button>
                    </div>
                ))}
            </div>
        </ToastContext.Provider>
    );
}

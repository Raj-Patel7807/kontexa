"use client";

import * as React from "react";

export type ToastVariant = "info" | "success" | "error";

interface ToastItem {
    id: number;
    message: string;
    variant: ToastVariant;
}

type Notify = (message: string, variant?: ToastVariant) => void;

const ToastContext = React.createContext<Notify | null>(null);

const DURATION_MS = 4000;

/** Short confirmation messages, stacked bottom-right and announced politely. */
export function ToastProvider({ children }: { children: React.ReactNode }) {
    const [items, setItems] = React.useState<ToastItem[]>([]);
    const nextId = React.useRef(0);

    const dismiss = React.useCallback((id: number) => {
        setItems((prev) => prev.filter((t) => t.id !== id));
    }, []);

    const notify = React.useCallback<Notify>(
        (message, variant = "success") => {
            const id = ++nextId.current;
            setItems((prev) => [...prev.slice(-2), { id, message, variant }]);
            window.setTimeout(() => dismiss(id), DURATION_MS);
        },
        [dismiss],
    );

    return (
        <ToastContext.Provider value={notify}>
            {children}
            <div
                role="status"
                aria-live="polite"
                className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-[min(22rem,calc(100vw-2rem))] flex-col gap-2"
            >
                {items.map((t) => (
                    <ToastCard key={t.id} item={t} onDismiss={() => dismiss(t.id)} />
                ))}
            </div>
        </ToastContext.Provider>
    );
}

function ToastCard({ item, onDismiss }: { item: ToastItem; onDismiss: () => void }) {
    const dot = {
        info: "bg-indigo-400",
        success: "bg-emerald-400",
        error: "bg-rose-400",
    }[item.variant];
    return (
        <div className="pointer-events-auto flex items-center gap-3 rounded-xl border border-white/10 bg-zinc-900/95 px-3.5 py-3 text-sm text-zinc-100 shadow-pop backdrop-blur animate-toast-in">
            <span className={`h-2 w-2 shrink-0 rounded-full ${dot}`} aria-hidden="true" />
            <span className="min-w-0 flex-1 break-words">{item.message}</span>
            <button
                type="button"
                onClick={onDismiss}
                className="rounded p-0.5 text-zinc-500 hover:text-zinc-200"
                aria-label="Dismiss notification"
            >
                <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden="true">
                    <path strokeLinecap="round" d="M6 6l12 12M18 6L6 18" />
                </svg>
            </button>
        </div>
    );
}

/** Returns `notify(message, variant)`; a no-op outside the provider so components stay reusable. */
export function useToast(): Notify {
    return React.useContext(ToastContext) ?? noop;
}

function noop() {}

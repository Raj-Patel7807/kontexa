import * as React from "react";
import { Button } from "./button";

export interface ModalProps {
    isOpen: boolean;
    onClose: () => void;
    title: string;
    description?: string;
    children: React.ReactNode;
}

const FOCUSABLE =
    'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

/** Accessible dialog: focus moves inside, Tab stays inside, Escape closes, focus returns after. */
export function Modal({ isOpen, onClose, title, description, children }: ModalProps) {
    const panelRef = React.useRef<HTMLDivElement>(null);
    const titleId = React.useId();
    const onCloseRef = React.useRef(onClose);
    React.useEffect(() => {
        onCloseRef.current = onClose;
    });

    React.useEffect(() => {
        if (!isOpen) return;
        const previous = document.activeElement as HTMLElement | null;
        const panel = panelRef.current;
        (panel?.querySelector<HTMLElement>(FOCUSABLE) ?? panel)?.focus();
        document.body.style.overflow = "hidden";

        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key === "Escape") {
                e.stopPropagation();
                onCloseRef.current();
            } else if (e.key === "Tab" && panel) {
                const items = Array.from(panel.querySelectorAll<HTMLElement>(FOCUSABLE));
                if (items.length === 0) return;
                const first = items[0];
                const last = items[items.length - 1];
                if (e.shiftKey && document.activeElement === first) {
                    e.preventDefault();
                    last.focus();
                } else if (!e.shiftKey && document.activeElement === last) {
                    e.preventDefault();
                    first.focus();
                }
            }
        };
        window.addEventListener("keydown", onKeyDown);
        return () => {
            document.body.style.overflow = "";
            window.removeEventListener("keydown", onKeyDown);
            previous?.focus?.();
        };
    }, [isOpen]);

    if (!isOpen) return null;

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
            <div className="fixed inset-0 bg-black/60 backdrop-blur-sm animate-fade-in" aria-hidden="true" onClick={onClose} />
            <div
                ref={panelRef}
                role="dialog"
                aria-modal="true"
                aria-labelledby={titleId}
                tabIndex={-1}
                className="relative z-10 w-full max-w-md rounded-2xl border border-white/10 bg-zinc-900/95 p-5 shadow-pop animate-scale-in focus:outline-none"
            >
                <div className="flex items-start justify-between gap-4">
                    <div>
                        <h2 id={titleId} className="text-base font-semibold text-zinc-100">
                            {title}
                        </h2>
                        {description && (
                            <p className="mt-1 text-sm text-zinc-400">{description}</p>
                        )}
                    </div>
                    <button
                        type="button"
                        onClick={onClose}
                        aria-label="Close dialog"
                        className="rounded-md p-1 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100"
                    >
                        <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                        </svg>
                    </button>
                </div>
                <div className="mt-4">{children}</div>
            </div>
        </div>
    );
}

export interface ConfirmDialogProps {
    isOpen: boolean;
    title: string;
    description: string;
    confirmLabel: string;
    onConfirm: () => void | Promise<void>;
    onClose: () => void;
}

/** Confirmation for destructive actions; the confirm button shows progress until it settles. */
export function ConfirmDialog({
    isOpen,
    title,
    description,
    confirmLabel,
    onConfirm,
    onClose,
}: ConfirmDialogProps) {
    const [busy, setBusy] = React.useState(false);
    return (
        <Modal isOpen={isOpen} onClose={busy ? () => undefined : onClose} title={title} description={description}>
            <div className="flex justify-end gap-2">
                <Button type="button" variant="ghost" size="sm" onClick={onClose} disabled={busy}>
                    Cancel
                </Button>
                <Button
                    type="button"
                    variant="danger"
                    size="sm"
                    isLoading={busy}
                    onClick={async () => {
                        setBusy(true);
                        try {
                            await onConfirm();
                        } finally {
                            setBusy(false);
                        }
                    }}
                >
                    {confirmLabel}
                </Button>
            </div>
        </Modal>
    );
}

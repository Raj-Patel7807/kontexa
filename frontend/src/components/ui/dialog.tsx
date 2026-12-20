"use client";

import * as React from "react";
import { X } from "lucide-react";
import { cx } from "@/lib/format";
import { Button, IconButton } from "./button";

/** Modal built on <dialog>, which provides focus trapping, Escape and inertness. */
export function Dialog({
    open,
    onClose,
    title,
    children,
    wide = false,
}: {
    open: boolean;
    onClose: () => void;
    title: string;
    children: React.ReactNode;
    wide?: boolean;
}) {
    const ref = React.useRef<HTMLDialogElement>(null);
    const titleId = React.useId();
    React.useEffect(() => {
        const dialog = ref.current;
        if (open && !dialog?.open) dialog?.showModal();
        if (!open && dialog?.open) dialog.close();
    }, [open]);
    return (
        <dialog
            ref={ref}
            aria-labelledby={titleId}
            onClose={onClose}
            onClick={(event) => event.target === ref.current && onClose()}
            className={cx(
                "m-auto max-h-[85dvh] w-[calc(100vw-2rem)] rounded-lg border border-line-strong bg-surface p-0 text-ink shadow-2xl shadow-black/25 backdrop:bg-black/45 open:animate-appear",
                wide ? "max-w-2xl" : "max-w-md",
            )}
        >
            {open && (
                <div className="flex max-h-[85dvh] flex-col">
                    <header className="flex items-center justify-between border-b px-5 py-3">
                        <h2 id={titleId} className="font-semibold">
                            {title}
                        </h2>
                        <IconButton label="Close" onClick={onClose}>
                            <X size={17} />
                        </IconButton>
                    </header>
                    <div className="min-h-0 overflow-y-auto p-5">{children}</div>
                </div>
            )}
        </dialog>
    );
}

/** Ask before something that cannot be undone. */
export function ConfirmDialog({
    open,
    onClose,
    title,
    children,
    action,
    onConfirm,
    busy,
}: {
    open: boolean;
    onClose: () => void;
    title: string;
    children: React.ReactNode;
    action: string;
    onConfirm: () => void;
    busy?: boolean;
}) {
    return (
        <Dialog open={open} onClose={onClose} title={title}>
            <div className="text-sm text-muted">{children}</div>
            <div className="mt-5 flex justify-end gap-2">
                <Button onClick={onClose}>Cancel</Button>
                <Button variant="danger" onClick={onConfirm} busy={busy}>
                    {action}
                </Button>
            </div>
        </Dialog>
    );
}

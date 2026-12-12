"use client";

import * as React from "react";
import { errorMessage } from "@/app/lib/api";
import { IngestionJobItem, createTextDocumentApi, uploadDocumentFileApi } from "@/app/lib/knowledge";
import { Alert, Button, FileIcon, Input, Modal, UploadIcon, XIcon } from "@/components/ui";

/** Mirrors backend/src/kontexa/knowledge/validators.py. */
export const ALLOWED_EXTENSIONS = [".md", ".markdown", ".txt", ".pdf", ".py", ".js", ".ts", ".tsx", ".json", ".yaml", ".yml", ".csv"];
export const MAX_FILE_BYTES = 25 * 1024 * 1024;

export function validateFile(file: File): string | null {
    const dot = file.name.lastIndexOf(".");
    const ext = dot >= 0 ? file.name.slice(dot).toLowerCase() : "";
    if (!ALLOWED_EXTENSIONS.includes(ext)) return `“${ext || file.name}” files are not supported.`;
    if (file.size === 0) return "The file is empty.";
    if (file.size > MAX_FILE_BYTES) return "The file is larger than 25 MB.";
    return null;
}

function formatSize(bytes: number): string {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function UploadDialog({
    open,
    onClose,
    workspaceId,
    projectId,
    onUploaded,
    droppedFile = null,
}: {
    open: boolean;
    onClose: () => void;
    workspaceId: string;
    projectId: string;
    onUploaded: (job: IngestionJobItem) => void;
    /** A file dropped on the page; it is selected when the dialog opens. */
    droppedFile?: File | null;
}) {
    const [mode, setMode] = React.useState<"file" | "text">("file");
    const [file, setFile] = React.useState<File | null>(null);
    const [dragging, setDragging] = React.useState(false);
    const [title, setTitle] = React.useState("");
    const [text, setText] = React.useState("");
    const [busy, setBusy] = React.useState(false);
    const [error, setError] = React.useState<string | null>(null);
    const [seenDrop, setSeenDrop] = React.useState<File | null>(null);
    if (droppedFile !== seenDrop) {
        setSeenDrop(droppedFile);
        if (droppedFile) {
            setMode("file");
            setFile(droppedFile);
            setError(validateFile(droppedFile));
        }
    }

    const pick = (picked: File | null) => {
        setFile(picked);
        setError(picked ? validateFile(picked) : null);
    };

    const reset = () => {
        setFile(null);
        setTitle("");
        setText("");
        setError(null);
    };
    const close = () => {
        if (busy) return;
        reset();
        onClose();
    };

    const submit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);
        if (mode === "file") {
            if (!file) return setError("Choose a file.");
            const invalid = validateFile(file);
            if (invalid) return setError(invalid);
        } else if (!title.trim() || !text.trim()) {
            return setError("A title and some text are required.");
        }
        setBusy(true);
        try {
            const job =
                mode === "file" && file
                    ? await uploadDocumentFileApi(workspaceId, projectId, file, title.trim() || undefined)
                    : await createTextDocumentApi(workspaceId, projectId, title.trim(), text.trim());
            reset();
            onUploaded(job);
        } catch (err) {
            setError(errorMessage(err));
        } finally {
            setBusy(false);
        }
    };

    const tab = (value: "file" | "text", label: string) => (
        <button
            type="button"
            role="tab"
            aria-selected={mode === value}
            onClick={() => setMode(value)}
            className={`flex-1 rounded-md px-3 py-1.5 text-sm transition-colors ${mode === value ? "bg-white/[0.08] text-white shadow-card" : "text-zinc-400 hover:text-zinc-200"}`}
        >
            {label}
        </button>
    );

    return (
        <Modal isOpen={open} onClose={close} title="Add a document" description="Documents are split into chunks and indexed for search and answers.">
            <form onSubmit={submit} className="space-y-4">
                <div role="tablist" aria-label="Document source" className="flex gap-1 rounded-lg border border-white/[0.08] bg-black/20 p-1">
                    {tab("file", "Upload file")}
                    {tab("text", "Paste text")}
                </div>
                {mode === "file" ? (
                    <div className="space-y-1.5">
                        <input
                            id="doc-file"
                            type="file"
                            accept={ALLOWED_EXTENSIONS.join(",")}
                            onChange={(e) => pick(e.target.files?.[0] ?? null)}
                            className="peer sr-only"
                        />
                        {file ? (
                            <div className="flex items-center gap-3 rounded-xl border border-white/10 bg-white/[0.03] p-3 animate-fade-in">
                                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-indigo-500/10 text-indigo-300">
                                    <FileIcon className="h-4 w-4" />
                                </span>
                                <span className="min-w-0 flex-1">
                                    <span className="block truncate text-sm text-zinc-100">{file.name}</span>
                                    <span className="block text-xs text-zinc-500">{formatSize(file.size)}</span>
                                </span>
                                <button
                                    type="button"
                                    onClick={() => pick(null)}
                                    aria-label="Remove file"
                                    className="rounded-md p-1 text-zinc-500 hover:bg-white/[0.06] hover:text-zinc-200"
                                >
                                    <XIcon className="h-4 w-4" />
                                </button>
                            </div>
                        ) : (
                            <label
                                htmlFor="doc-file"
                                onDragOver={(e) => {
                                    e.preventDefault();
                                    setDragging(true);
                                }}
                                onDragLeave={() => setDragging(false)}
                                onDrop={(e) => {
                                    e.preventDefault();
                                    setDragging(false);
                                    pick(e.dataTransfer.files?.[0] ?? null);
                                }}
                                className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border border-dashed px-4 py-8 text-center transition-colors peer-focus-visible:outline-2 peer-focus-visible:outline-indigo-400 ${
                                    dragging ? "border-indigo-400/70 bg-indigo-500/10" : "border-white/15 hover:border-white/25 hover:bg-white/[0.02]"
                                }`}
                            >
                                <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-white/[0.05] text-zinc-300">
                                    <UploadIcon className="h-5 w-5" />
                                </span>
                                <span className="text-sm text-zinc-200">
                                    <span className="font-medium text-indigo-300">Choose a file</span> or drag it here
                                </span>
                            </label>
                        )}
                        <p className="text-xs text-zinc-500">
                            PDF, Markdown, text, CSV, JSON, YAML or source files (.py, .js, .ts, .tsx), up to 25 MB.
                        </p>
                    </div>
                ) : (
                    <div className="space-y-1.5">
                        <label htmlFor="doc-text" className="block text-xs font-medium text-zinc-300">
                            Text
                        </label>
                        <textarea
                            id="doc-text"
                            rows={8}
                            value={text}
                            onChange={(e) => setText(e.target.value)}
                            className="w-full rounded-lg border border-white/[0.08] bg-zinc-900/70 px-3 py-2 text-sm text-zinc-100 focus:border-indigo-500/80 focus:outline-none focus:ring-4 focus:ring-indigo-500/20"
                        />
                    </div>
                )}
                <Input
                    label={mode === "file" ? "Title (optional)" : "Title"}
                    id="doc-title"
                    maxLength={255}
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                />
                {error && <Alert>{error}</Alert>}
                <div className="flex items-center justify-end gap-2">
                    {busy && (
                        <span role="status" className="mr-auto text-xs text-zinc-400">
                            Uploading and indexing…
                        </span>
                    )}
                    <Button type="button" variant="ghost" size="sm" onClick={close} disabled={busy}>
                        Cancel
                    </Button>
                    <Button type="submit" size="sm" isLoading={busy}>
                        Add document
                    </Button>
                </div>
            </form>
        </Modal>
    );
}

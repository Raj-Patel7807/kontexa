"use client";

import * as React from "react";
import { errorMessage } from "@/app/lib/api";
import { IngestionJobItem, createTextDocumentApi, uploadDocumentFileApi } from "@/app/lib/knowledge";
import { Alert, Button, Input, Modal } from "@/components/ui";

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

export function UploadDialog({
    open,
    onClose,
    workspaceId,
    projectId,
    onUploaded,
}: {
    open: boolean;
    onClose: () => void;
    workspaceId: string;
    projectId: string;
    onUploaded: (job: IngestionJobItem) => void;
}) {
    const [mode, setMode] = React.useState<"file" | "text">("file");
    const [file, setFile] = React.useState<File | null>(null);
    const [title, setTitle] = React.useState("");
    const [text, setText] = React.useState("");
    const [busy, setBusy] = React.useState(false);
    const [error, setError] = React.useState<string | null>(null);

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
            className={`flex-1 rounded-md px-3 py-1.5 text-sm ${mode === value ? "bg-zinc-800 text-white" : "text-zinc-400 hover:text-zinc-200"}`}
        >
            {label}
        </button>
    );

    return (
        <Modal isOpen={open} onClose={close} title="Add a document" description="Documents are split into chunks and indexed for search and answers.">
            <form onSubmit={submit} className="space-y-4">
                <div role="tablist" aria-label="Document source" className="flex gap-1 rounded-lg border border-zinc-800 p-1">
                    {tab("file", "Upload file")}
                    {tab("text", "Paste text")}
                </div>
                {mode === "file" ? (
                    <div className="space-y-1.5">
                        <label htmlFor="doc-file" className="block text-xs font-medium text-zinc-300">
                            File
                        </label>
                        <input
                            id="doc-file"
                            type="file"
                            accept={ALLOWED_EXTENSIONS.join(",")}
                            onChange={(e) => {
                                const picked = e.target.files?.[0] ?? null;
                                setFile(picked);
                                setError(picked ? validateFile(picked) : null);
                            }}
                            className="block w-full text-sm text-zinc-300 file:mr-3 file:rounded-md file:border-0 file:bg-zinc-800 file:px-3 file:py-1.5 file:text-sm file:text-zinc-100"
                        />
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
                            className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100 focus:border-indigo-500 focus:outline-none"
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

"use client";

import * as React from "react";
import { useEffect, useState, useRef, useTransition } from "react";
import { useRouter } from "next/navigation";
import { getCurrentUserApi, getCsrfTokenApi, UserProfile } from "../lib/auth";
import { listWorkspacesApi, WorkspaceItem } from "../lib/workspaces";
import {
    listDocumentsApi,
    listDocumentChunksApi,
    uploadDocumentFileApi,
    createTextDocumentApi,
    deleteDocumentApi,
    DocumentItem,
    DocumentChunkItem,
} from "../lib/knowledge";
import { AppShell } from "@/components/app-shell";
import {
    Button,
    Input,
    Modal,
    Badge,
    EmptyState,
    ErrorBoundary,
    Skeleton,
} from "@/components/ui";

export default function KnowledgePage() {
    const router = useRouter();
    const [user, setUser] = useState<UserProfile | null>(null);
    const [csrfToken, setCsrfToken] = useState<string>("");
    const [workspaces, setWorkspaces] = useState<WorkspaceItem[]>([]);
    const [selectedWorkspace, setSelectedWorkspace] =
        useState<WorkspaceItem | null>(null);

    // Documents state
    const [documents, setDocuments] = useState<DocumentItem[]>([]);
    const [selectedDoc, setSelectedDoc] = useState<DocumentItem | null>(null);
    const [docChunks, setDocChunks] = useState<DocumentChunkItem[]>([]);
    const [chunksLoading, setChunksLoading] = useState(false);

    // Upload modal state
    const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
    const [uploadTitle, setUploadTitle] = useState("");
    const [selectedFile, setSelectedFile] = useState<File | null>(null);
    const [textContent, setTextContent] = useState("");
    const [activeTab, setActiveTab] = useState<"file" | "text">("file");

    const [loading, setLoading] = useState(true);
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [successNotice, setSuccessNotice] = useState<string | null>(null);
    const [isPending, startTransition] = useTransition();

    const fileInputRef = useRef<HTMLInputElement>(null);

    // Load user & workspaces
    useEffect(() => {
        let mounted = true;
        async function init() {
            try {
                const userData = await getCurrentUserApi();
                if (!mounted) return;
                setUser(userData);

                const csrfData = await getCsrfTokenApi().catch(() => ({
                    csrf_token: "",
                }));
                if (mounted) setCsrfToken(csrfData.csrf_token);

                const wsList = await listWorkspacesApi();
                if (!mounted) return;
                setWorkspaces(wsList);

                if (wsList.length > 0) {
                    setSelectedWorkspace(wsList[0]);
                }
            } catch {
                router.push("/login");
            } finally {
                if (mounted) setLoading(false);
            }
        }
        init();
        return () => {
            mounted = false;
        };
    }, [router]);

    // Load documents when workspace selected
    useEffect(() => {
        if (!selectedWorkspace) return;
        const wsId = selectedWorkspace.id;

        let mounted = true;
        async function loadDocs() {
            try {
                setError(null);
                // Default to workspace ID as project ID if no project specified
                const docs = await listDocumentsApi(wsId, wsId);
                if (!mounted) return;
                setDocuments(docs);
                if (docs.length > 0) {
                    setSelectedDoc(docs[0]);
                } else {
                    setSelectedDoc(null);
                }
            } catch (err: unknown) {
                if (mounted)
                    setError(
                        err instanceof Error
                            ? err.message
                            : "Failed to load documents",
                    );
            }
        }
        loadDocs();
        return () => {
            mounted = false;
        };
    }, [selectedWorkspace]);

    // Load chunks when selected document changes
    useEffect(() => {
        if (!selectedWorkspace || !selectedDoc) return;
        const wsId = selectedWorkspace.id;
        const docId = selectedDoc.id;

        let mounted = true;
        async function loadChunks() {
            setChunksLoading(true);
            try {
                const chunks = await listDocumentChunksApi(wsId, wsId, docId);
                if (!mounted) return;
                setDocChunks(chunks);
            } catch (err: unknown) {
                if (mounted)
                    setError(
                        err instanceof Error
                            ? err.message
                            : "Failed to load document chunks",
                    );
            } finally {
                if (mounted) setChunksLoading(false);
            }
        }
        loadChunks();
        return () => {
            mounted = false;
        };
    }, [selectedWorkspace, selectedDoc]);

    const handleUploadSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!selectedWorkspace) return;

        setIsSubmitting(true);
        setError(null);
        setSuccessNotice(null);

        try {
            let jobResult;
            if (activeTab === "file") {
                if (!selectedFile) {
                    throw new Error("Please select a file to upload");
                }
                jobResult = await uploadDocumentFileApi(
                    selectedWorkspace.id,
                    selectedWorkspace.id,
                    selectedFile,
                    uploadTitle.trim() || undefined,
                    csrfToken,
                );
            } else {
                if (!uploadTitle.trim() || !textContent.trim()) {
                    throw new Error("Title and document content are required");
                }
                jobResult = await createTextDocumentApi(
                    selectedWorkspace.id,
                    selectedWorkspace.id,
                    uploadTitle.trim(),
                    textContent.trim(),
                    csrfToken,
                );
            }

            setSuccessNotice(jobResult.message);
            setIsUploadModalOpen(false);
            setSelectedFile(null);
            setUploadTitle("");
            setTextContent("");

            // Reload document list
            const freshDocs = await listDocumentsApi(
                selectedWorkspace.id,
                selectedWorkspace.id,
            );
            setDocuments(freshDocs);
            if (jobResult.document_id) {
                const matching = freshDocs.find(
                    (d) => d.id === jobResult.document_id,
                );
                if (matching) setSelectedDoc(matching);
            }
        } catch (err: unknown) {
            setError(err instanceof Error ? err.message : "Ingestion failed");
        } finally {
            setIsSubmitting(false);
        }
    };

    const handleDeleteDocument = async (docId: string) => {
        if (!selectedWorkspace) return;
        if (
            !window.confirm(
                "Are you sure you want to delete this document and all its chunks?",
            )
        )
            return;

        startTransition(async () => {
            try {
                await deleteDocumentApi(
                    selectedWorkspace.id,
                    selectedWorkspace.id,
                    docId,
                    csrfToken,
                );
                const filtered = documents.filter((d) => d.id !== docId);
                setDocuments(filtered);
                if (selectedDoc?.id === docId) {
                    setSelectedDoc(filtered.length > 0 ? filtered[0] : null);
                    setDocChunks([]);
                }
                setSuccessNotice("Document successfully deleted.");
            } catch (err: unknown) {
                setError(
                    err instanceof Error
                        ? err.message
                        : "Failed to delete document",
                );
            }
        });
    };

    if (loading || !user) {
        return (
            <div className="flex h-screen w-screen items-center justify-center bg-slate-950">
                <Skeleton className="h-12 w-12 rounded-xl" />
            </div>
        );
    }

    return (
        <ErrorBoundary>
            <AppShell
                user={user}
                workspaces={workspaces}
                currentWorkspace={selectedWorkspace}
                onSelectWorkspace={(ws) => setSelectedWorkspace(ws)}
                onOpenCreateWorkspace={() => {}}
                csrfToken={csrfToken}
            >
                <div className="flex flex-col h-[calc(100vh-4rem)] p-6 max-w-7xl mx-auto w-full">
                    {/* Header */}
                    <div className="flex items-center justify-between pb-6 border-b border-slate-800">
                        <div>
                            <h1 className="text-xl font-bold tracking-tight text-white flex items-center gap-2">
                                Knowledge Base & Document Ingestion
                                <Badge variant="info">Sprint 13</Badge>
                            </h1>
                            <p className="text-xs text-slate-400 mt-1">
                                Upload Markdown, TXT, or PDF documents to build
                                context for AI engineering workflows.
                            </p>
                        </div>
                        <Button
                            size="sm"
                            onClick={() => {
                                setError(null);
                                setSuccessNotice(null);
                                setIsUploadModalOpen(true);
                            }}
                        >
                            + Ingest Document
                        </Button>
                    </div>

                    {/* Feedback Notices */}
                    {error && (
                        <div className="mt-4 p-3 bg-red-500/10 border border-red-500/30 rounded-xl text-xs text-red-400 flex items-center justify-between">
                            <span>{error}</span>
                            <button
                                onClick={() => setError(null)}
                                className="text-slate-400 hover:text-white"
                            >
                                ✕
                            </button>
                        </div>
                    )}
                    {successNotice && (
                        <div className="mt-4 p-3 bg-emerald-500/10 border border-emerald-500/30 rounded-xl text-xs text-emerald-400 flex items-center justify-between">
                            <span>{successNotice}</span>
                            <button
                                onClick={() => setSuccessNotice(null)}
                                className="text-slate-400 hover:text-white"
                            >
                                ✕
                            </button>
                        </div>
                    )}

                    {/* Master-Detail Layout */}
                    <div className="flex-1 grid grid-cols-1 md:grid-cols-3 gap-6 pt-6 overflow-hidden">
                        {/* Documents List */}
                        <div className="bg-slate-900/40 border border-slate-800 rounded-2xl flex flex-col overflow-hidden">
                            <div className="p-4 border-b border-slate-800 flex items-center justify-between">
                                <span className="text-xs font-semibold text-slate-200">
                                    Indexed Documents
                                </span>
                                <span className="text-[10px] font-mono text-slate-500">
                                    {documents.length} files
                                </span>
                            </div>
                            <div className="flex-1 overflow-y-auto p-2 space-y-1.5">
                                {documents.length === 0 ? (
                                    <EmptyState
                                        title="No documents yet"
                                        description="Upload your engineering specifications, architecture ADRs, or technical notes."
                                    />
                                ) : (
                                    documents.map((doc) => {
                                        const isSelected =
                                            selectedDoc?.id === doc.id;
                                        return (
                                            <div
                                                key={doc.id}
                                                onClick={() =>
                                                    setSelectedDoc(doc)
                                                }
                                                className={`p-3 rounded-xl cursor-pointer transition-all border ${
                                                    isSelected
                                                        ? "bg-indigo-600/10 border-indigo-500/40 text-white"
                                                        : "bg-slate-950/40 border-slate-800/80 hover:border-slate-700 text-slate-300"
                                                }`}
                                            >
                                                <div className="flex items-center justify-between">
                                                    <span className="text-xs font-medium truncate max-w-[200px]">
                                                        {doc.title ||
                                                            doc.filename ||
                                                            "Untitled"}
                                                    </span>
                                                    <span className="text-[10px] font-mono text-slate-500">
                                                        {doc.total_chunks}{" "}
                                                        chunks
                                                    </span>
                                                </div>
                                                <div className="flex items-center gap-2 mt-1">
                                                    <span className="text-[10px] font-mono text-slate-500">
                                                        {new Date(
                                                            doc.created_at,
                                                        ).toLocaleDateString()}
                                                    </span>
                                                    {doc.content_hash && (
                                                        <span className="text-[9px] font-mono text-slate-600 truncate max-w-[100px]">
                                                            #
                                                            {doc.content_hash.slice(
                                                                0,
                                                                8,
                                                            )}
                                                        </span>
                                                    )}
                                                </div>
                                            </div>
                                        );
                                    })
                                )}
                            </div>
                        </div>

                        {/* Document Detail & Chunks Viewer */}
                        <div className="md:col-span-2 bg-slate-900/40 border border-slate-800 rounded-2xl flex flex-col overflow-hidden">
                            {!selectedDoc ? (
                                <EmptyState
                                    title="No document selected"
                                    description="Select a document from the left list to inspect its extracted text chunks."
                                />
                            ) : (
                                <>
                                    <div className="p-4 border-b border-slate-800 flex items-center justify-between">
                                        <div>
                                            <h2 className="text-sm font-semibold text-white">
                                                {selectedDoc.title ||
                                                    selectedDoc.filename}
                                            </h2>
                                            <span className="text-[10px] font-mono text-slate-500">
                                                Doc ID: {selectedDoc.id} ·
                                                SHA-256:{" "}
                                                {selectedDoc.content_hash?.slice(
                                                    0,
                                                    16,
                                                )}
                                                ...
                                            </span>
                                        </div>
                                        <Button
                                            variant="danger"
                                            size="sm"
                                            onClick={() =>
                                                handleDeleteDocument(
                                                    selectedDoc.id,
                                                )
                                            }
                                            isLoading={isPending}
                                        >
                                            Delete
                                        </Button>
                                    </div>

                                    <div className="flex-1 overflow-y-auto p-4 space-y-4">
                                        <div className="text-xs font-semibold text-slate-300 flex items-center justify-between">
                                            <span>
                                                Sliding Window Chunks (500
                                                tokens / 50 overlap)
                                            </span>
                                            <span className="text-[10px] font-mono text-indigo-400">
                                                {docChunks.length} chunks
                                                generated
                                            </span>
                                        </div>

                                        {chunksLoading ? (
                                            <div className="space-y-3">
                                                <Skeleton className="h-20 w-full rounded-xl" />
                                                <Skeleton className="h-20 w-full rounded-xl" />
                                                <Skeleton className="h-20 w-full rounded-xl" />
                                            </div>
                                        ) : docChunks.length === 0 ? (
                                            <EmptyState
                                                title="No chunks found"
                                                description="Document has not been processed into chunks yet."
                                            />
                                        ) : (
                                            docChunks.map((chunk) => (
                                                <div
                                                    key={chunk.id}
                                                    className="p-4 bg-slate-950 border border-slate-800 rounded-xl space-y-2 text-xs"
                                                >
                                                    <div className="flex items-center justify-between border-b border-slate-800/60 pb-2">
                                                        <span className="font-mono text-[10px] text-indigo-400 font-semibold">
                                                            Chunk #
                                                            {chunk.chunk_index}
                                                        </span>
                                                        <span className="font-mono text-[10px] text-slate-500">
                                                            ~
                                                            {chunk.token_count_approx ||
                                                                0}{" "}
                                                            tokens
                                                        </span>
                                                    </div>
                                                    <p className="text-slate-300 font-mono text-[11px] leading-relaxed whitespace-pre-wrap">
                                                        {chunk.content}
                                                    </p>
                                                </div>
                                            ))
                                        )}
                                    </div>
                                </>
                            )}
                        </div>
                    </div>
                </div>

                {/* Modal: Ingest Document */}
                <Modal
                    isOpen={isUploadModalOpen}
                    onClose={() => setIsUploadModalOpen(false)}
                    title="Ingest Knowledge Document"
                >
                    <div className="space-y-4">
                        <div className="flex border-b border-slate-800">
                            <button
                                type="button"
                                onClick={() => setActiveTab("file")}
                                className={`px-4 py-2 text-xs font-medium border-b-2 transition-colors ${
                                    activeTab === "file"
                                        ? "border-indigo-500 text-indigo-400"
                                        : "border-transparent text-slate-400 hover:text-white"
                                }`}
                            >
                                Upload File (.md, .txt, .pdf)
                            </button>
                            <button
                                type="button"
                                onClick={() => setActiveTab("text")}
                                className={`px-4 py-2 text-xs font-medium border-b-2 transition-colors ${
                                    activeTab === "text"
                                        ? "border-indigo-500 text-indigo-400"
                                        : "border-transparent text-slate-400 hover:text-white"
                                }`}
                            >
                                Raw Markdown / Text
                            </button>
                        </div>

                        <form
                            onSubmit={handleUploadSubmit}
                            className="space-y-4"
                        >
                            <Input
                                label="Document Title"
                                placeholder="e.g. Architecture Overview, API Spec"
                                value={uploadTitle}
                                onChange={(e) => setUploadTitle(e.target.value)}
                            />

                            {activeTab === "file" ? (
                                <div>
                                    <label className="block text-xs font-medium text-slate-300 mb-1.5">
                                        Select Document
                                    </label>
                                    <input
                                        ref={fileInputRef}
                                        type="file"
                                        accept=".md,.markdown,.txt,.pdf,.py,.ts,.tsx,.json,.yaml,.yml"
                                        onChange={(e) =>
                                            setSelectedFile(
                                                e.target.files?.[0] || null,
                                            )
                                        }
                                        className="block w-full text-xs text-slate-400 file:mr-4 file:py-2 file:px-4 file:rounded-xl file:border-0 file:text-xs file:font-semibold file:bg-indigo-600 file:text-white hover:file:bg-indigo-500 cursor-pointer"
                                    />
                                    <p className="text-[10px] text-slate-500 mt-1">
                                        Max size: 25 MB. Supports Markdown, TXT,
                                        PDF, and source code files.
                                    </p>
                                </div>
                            ) : (
                                <div>
                                    <label className="block text-xs font-medium text-slate-300 mb-1.5">
                                        Content (Markdown)
                                    </label>
                                    <textarea
                                        rows={8}
                                        required
                                        value={textContent}
                                        onChange={(e) =>
                                            setTextContent(e.target.value)
                                        }
                                        placeholder="# Project Context\n\nExplain technical conventions and rules..."
                                        className="w-full bg-slate-950 border border-slate-800 rounded-xl p-3 text-xs text-slate-200 focus:outline-none focus:border-indigo-500 font-mono"
                                    />
                                </div>
                            )}

                            <div className="flex justify-end gap-2 pt-2 border-t border-slate-800">
                                <Button
                                    type="button"
                                    variant="ghost"
                                    size="sm"
                                    onClick={() => setIsUploadModalOpen(false)}
                                >
                                    Cancel
                                </Button>
                                <Button
                                    type="submit"
                                    size="sm"
                                    isLoading={isSubmitting}
                                >
                                    Process & Ingest
                                </Button>
                            </div>
                        </form>
                    </div>
                </Modal>
            </AppShell>
        </ErrorBoundary>
    );
}

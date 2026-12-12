"use client";

import * as React from "react";
import type { ConversationItem } from "@/app/lib/conversations";
import { Button, Skeleton } from "@/components/ui";

export interface ConversationListProps {
    conversations: ConversationItem[];
    loading: boolean;
    selectedId: string | null;
    canEdit: boolean;
    onSelect: (conversation: ConversationItem) => void;
    onNew: () => void;
    onRename: (conversation: ConversationItem) => void;
    onDelete: (conversation: ConversationItem) => void;
}

export function ConversationList({
    conversations,
    loading,
    selectedId,
    canEdit,
    onSelect,
    onNew,
    onRename,
    onDelete,
}: ConversationListProps) {
    return (
        <div className="flex h-full flex-col">
            <div className="p-3">
                <Button variant="outline" size="sm" className="w-full" onClick={onNew}>
                    New chat
                </Button>
            </div>
            <h2 className="px-4 pb-1 text-xs font-medium text-zinc-500">History</h2>
            <div className="flex-1 overflow-y-auto px-2 pb-3">
                {loading ? (
                    <div className="space-y-2 p-2">
                        <Skeleton className="h-6 w-full" />
                        <Skeleton className="h-6 w-4/5" />
                        <Skeleton className="h-6 w-3/5" />
                    </div>
                ) : conversations.length === 0 ? (
                    <p className="px-2 py-4 text-sm text-zinc-500">No conversations yet.</p>
                ) : (
                    <ul className="space-y-0.5">
                        {conversations.map((c) => {
                            const selected = c.id === selectedId;
                            const title = c.title || "Untitled conversation";
                            return (
                                <li key={c.id} className="group relative">
                                    <button
                                        type="button"
                                        onClick={() => onSelect(c)}
                                        aria-current={selected ? "true" : undefined}
                                        className={`w-full truncate rounded-md py-1.5 pl-2.5 pr-16 text-left text-sm ${
                                            selected ? "bg-zinc-800 text-white" : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-100"
                                        }`}
                                        title={title}
                                    >
                                        {title}
                                    </button>
                                    {canEdit && (
                                        <div className="absolute inset-y-0 right-1 hidden items-center gap-0.5 group-focus-within:flex group-hover:flex">
                                            <button
                                                type="button"
                                                onClick={() => onRename(c)}
                                                aria-label={`Rename ${title}`}
                                                className="rounded px-1.5 py-0.5 text-xs text-zinc-400 hover:bg-zinc-700 hover:text-white"
                                            >
                                                Rename
                                            </button>
                                            <button
                                                type="button"
                                                onClick={() => onDelete(c)}
                                                aria-label={`Delete ${title}`}
                                                className="rounded px-1.5 py-0.5 text-xs text-zinc-400 hover:bg-rose-950 hover:text-rose-200"
                                            >
                                                ✕
                                            </button>
                                        </div>
                                    )}
                                </li>
                            );
                        })}
                    </ul>
                )}
            </div>
        </div>
    );
}

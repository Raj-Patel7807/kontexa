"use client";

import * as React from "react";
import type { ConversationItem } from "@/app/lib/conversations";
import { Button, EditIcon, PlusIcon, Skeleton, TrashIcon } from "@/components/ui";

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
                <Button variant="secondary" size="sm" className="w-full" onClick={onNew}>
                    <PlusIcon className="h-3.5 w-3.5" />
                    New chat
                </Button>
            </div>
            <h2 className="px-4 pb-1.5 text-[11px] font-medium uppercase tracking-wider text-zinc-500">History</h2>
            <div className="flex-1 overflow-y-auto px-2 pb-3">
                {loading ? (
                    <div className="space-y-2 p-2">
                        <Skeleton className="h-6 w-full" />
                        <Skeleton className="h-6 w-4/5" />
                        <Skeleton className="h-6 w-3/5" />
                    </div>
                ) : conversations.length === 0 ? (
                    <p className="px-2 py-4 text-sm text-zinc-500">No conversations yet. Your chats will appear here.</p>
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
                                        className={`w-full truncate rounded-lg py-1.5 pl-2.5 text-left text-sm transition-colors ${canEdit ? "group-hover:pr-14 group-focus-within:pr-14" : "pr-2.5"} ${
                                            selected ? "bg-white/[0.07] text-white" : "text-zinc-400 hover:bg-white/[0.03] hover:text-zinc-100"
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
                                                title="Rename"
                                                className="rounded-md p-1 text-zinc-400 hover:bg-white/10 hover:text-white"
                                            >
                                                <EditIcon className="h-3.5 w-3.5" />
                                            </button>
                                            <button
                                                type="button"
                                                onClick={() => onDelete(c)}
                                                aria-label={`Delete ${title}`}
                                                title="Delete"
                                                className="rounded-md p-1 text-zinc-400 hover:bg-rose-500/15 hover:text-rose-300"
                                            >
                                                <TrashIcon className="h-3.5 w-3.5" />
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

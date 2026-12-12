"use client";

import * as React from "react";
import { Kbd, SearchIcon } from "@/components/ui";

export interface PaletteItem {
    id: string;
    label: string;
    group: string;
    icon?: React.ReactNode;
    hint?: string;
    keywords?: string;
    run: () => void;
}

function matches(item: PaletteItem, query: string): boolean {
    const haystack = `${item.label} ${item.group} ${item.keywords ?? ""}`.toLowerCase();
    return query
        .toLowerCase()
        .split(/\s+/)
        .filter(Boolean)
        .every((word) => haystack.includes(word));
}

/** Searchable list of pages and actions. Arrow keys move, Enter runs, Escape closes. */
export function CommandPalette({ open, onClose, items }: { open: boolean; onClose: () => void; items: PaletteItem[] }) {
    if (!open) return null;
    return <PalettePanel onClose={onClose} items={items} />;
}

function PalettePanel({ onClose, items }: { onClose: () => void; items: PaletteItem[] }) {
    const [query, setQuery] = React.useState("");
    const [active, setActive] = React.useState(0);
    const listRef = React.useRef<HTMLUListElement>(null);
    const listId = React.useId();

    const visible = React.useMemo(() => items.filter((i) => matches(i, query)), [items, query]);
    const index = Math.min(active, Math.max(visible.length - 1, 0));

    React.useEffect(() => {
        const previous = document.activeElement as HTMLElement | null;
        document.body.style.overflow = "hidden";
        return () => {
            document.body.style.overflow = "";
            previous?.focus?.();
        };
    }, []);

    React.useEffect(() => {
        listRef.current?.querySelector(`[data-index="${index}"]`)?.scrollIntoView({ block: "nearest" });
    }, [index]);

    const run = (item: PaletteItem | undefined) => {
        if (!item) return;
        onClose();
        item.run();
    };

    const onKeyDown = (e: React.KeyboardEvent) => {
        if (e.key === "ArrowDown") {
            e.preventDefault();
            setActive((index + 1) % Math.max(visible.length, 1));
        } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((index - 1 + visible.length) % Math.max(visible.length, 1));
        } else if (e.key === "Enter") {
            e.preventDefault();
            run(visible[index]);
        } else if (e.key === "Escape") {
            e.preventDefault();
            e.stopPropagation();
            onClose();
        } else if (e.key === "Tab") {
            e.preventDefault();
        }
    };

    return (
        <div className="fixed inset-0 z-50 flex items-start justify-center p-4 pt-[12vh]">
            <div className="fixed inset-0 bg-black/60 backdrop-blur-sm animate-fade-in" aria-hidden="true" onClick={onClose} />
            <div
                role="dialog"
                aria-modal="true"
                aria-label="Command menu"
                className="relative z-10 w-full max-w-xl overflow-hidden rounded-2xl border border-white/10 bg-zinc-900/95 shadow-pop backdrop-blur animate-scale-in"
            >
                <div className="flex items-center gap-3 border-b border-white/[0.07] px-4">
                    <SearchIcon className="h-4 w-4 shrink-0 text-zinc-500" />
                    <input
                        autoFocus
                        role="combobox"
                        aria-expanded="true"
                        aria-controls={listId}
                        aria-activedescendant={visible[index] ? `${listId}-${visible[index].id}` : undefined}
                        aria-autocomplete="list"
                        aria-label="Search pages and actions"
                        placeholder="Search pages and actions…"
                        value={query}
                        onChange={(e) => {
                            setQuery(e.target.value);
                            setActive(0);
                        }}
                        onKeyDown={onKeyDown}
                        className="h-12 flex-1 bg-transparent text-[15px] text-zinc-100 placeholder:text-zinc-500 focus:outline-none focus-visible:outline-none"
                    />
                    <Kbd>Esc</Kbd>
                </div>
                <ul ref={listRef} id={listId} role="listbox" aria-label="Results" className="max-h-[min(24rem,60vh)] overflow-y-auto p-2">
                    {visible.length === 0 && <li className="px-3 py-8 text-center text-sm text-zinc-500">No results for “{query}”.</li>}
                    {visible.map((item, i) => {
                        const heading = i === 0 || visible[i - 1].group !== item.group ? item.group : null;
                        return (
                            <React.Fragment key={item.id}>
                                {heading && (
                                    <li role="presentation" className="px-3 pb-1 pt-3 text-[11px] font-medium uppercase tracking-wider text-zinc-500 first:pt-1">
                                        {heading}
                                    </li>
                                )}
                                <li
                                    id={`${listId}-${item.id}`}
                                    role="option"
                                    aria-selected={i === index}
                                    data-index={i}
                                    onMouseMove={() => i !== index && setActive(i)}
                                    onClick={() => run(item)}
                                    className={`flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
                                        i === index ? "bg-white/[0.07] text-white" : "text-zinc-300"
                                    }`}
                                >
                                    <span className={`shrink-0 ${i === index ? "text-indigo-300" : "text-zinc-500"}`}>{item.icon}</span>
                                    <span className="min-w-0 flex-1 truncate">{item.label}</span>
                                    {item.hint && <span className="shrink-0 text-xs text-zinc-500">{item.hint}</span>}
                                </li>
                            </React.Fragment>
                        );
                    })}
                </ul>
                <div className="flex items-center gap-4 border-t border-white/[0.07] px-4 py-2 text-[11px] text-zinc-500">
                    <span className="flex items-center gap-1">
                        <Kbd>↑</Kbd>
                        <Kbd>↓</Kbd> to move
                    </span>
                    <span className="flex items-center gap-1">
                        <Kbd>↵</Kbd> to select
                    </span>
                </div>
            </div>
        </div>
    );
}

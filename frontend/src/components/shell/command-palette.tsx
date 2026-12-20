"use client";

import * as React from "react";
import { useParams, useRouter } from "next/navigation";
import { fileHref, cx } from "@/lib/format";
import { useFiles, useRepositories, useSymbols } from "@/lib/queries";
import { STUDIO_TOOLS } from "@/components/studio/tools";
import { NAVIGATION } from "./sidebar";

const OPEN_EVENT = "kontexa:palette";

export const openPalette = () => window.dispatchEvent(new Event(OPEN_EVENT));

interface Item {
    key: string;
    group: string;
    label: string;
    detail?: string;
    href: string;
}

/** Every word of the query must occur in the text. */
function matches(text: string, query: string): boolean {
    const lower = text.toLowerCase();
    return query
        .toLowerCase()
        .split(/\s+/)
        .every((word) => lower.includes(word));
}

function useDebounced(value: string, ms: number): string {
    const [settled, setSettled] = React.useState(value);
    React.useEffect(() => {
        const timer = window.setTimeout(() => setSettled(value), ms);
        return () => window.clearTimeout(timer);
    }, [value, ms]);
    return settled;
}

/** Code of the open repository; rendered only while one is open. */
function CodeItems({ id, query, children }: {
    id: string;
    query: string;
    children: (items: Item[]) => React.ReactNode;
}) {
    const files = useFiles(id);
    const search = useDebounced(query, 150);
    const symbols = useSymbols(id, search, search.length > 1);
    const items: Item[] = [];
    if (query.length > 1) {
        for (const symbol of symbols.data?.slice(0, 8) ?? []) {
            items.push({
                key: symbol.id,
                group: "Symbols",
                label: symbol.qualified_name,
                detail: symbol.path,
                href: fileHref(id, symbol.path, symbol.start_line, symbol.end_line),
            });
        }
        for (const file of files.data?.filter((f) => matches(f.path, query)).slice(0, 12) ?? []) {
            items.push({ key: file.path, group: "Files", label: file.path, href: fileHref(id, file.path) });
        }
    }
    return children(items);
}

function PaletteBody({ close }: { close: () => void }) {
    const router = useRouter();
    const params = useParams<{ id?: string }>();
    const repositories = useRepositories();
    const repository = repositories.data?.find((r) => r.id === params.id);
    const [query, setQuery] = React.useState("");
    const [index, setIndex] = React.useState(0);
    const trimmed = query.trim();

    const items: Item[] = [
        ...(repository
            ? STUDIO_TOOLS.map((tool) => ({
                  key: `tool:${tool.slug}`,
                  group: repository.full_name,
                  label: tool.label,
                  href: `/repositories/${repository.id}${tool.slug && `/${tool.slug}`}`,
              }))
            : []),
        ...NAVIGATION.map((n) => ({ key: n.href, group: "Pages", label: n.label, href: n.href })),
        { key: "new-task", group: "Pages", label: "New task", href: "/tasks/new" },
        ...(repositories.data ?? []).map((r) => ({
            key: r.id,
            group: "Repositories",
            label: r.full_name,
            href: `/repositories/${r.id}`,
        })),
    ].filter((item) => !trimmed || matches(item.label, trimmed));

    const render = (code: Item[]) => {
        const all = [...code, ...items];
        const selected = Math.min(index, all.length - 1);
        const go = (item?: Item) => {
            if (!item) return;
            close();
            router.push(item.href);
        };
        return (
            <>
                <input
                    autoFocus
                    role="combobox"
                    aria-expanded="true"
                    aria-controls="palette-list"
                    aria-activedescendant={all[selected] ? `palette-${selected}` : undefined}
                    aria-label="Go to"
                    placeholder={
                        repository ? "Find a file, symbol or page" : "Find a page or repository"
                    }
                    value={query}
                    onChange={(event) => {
                        setQuery(event.target.value);
                        setIndex(0);
                    }}
                    onKeyDown={(event) => {
                        if (event.key === "ArrowDown") setIndex(Math.min(selected + 1, all.length - 1));
                        else if (event.key === "ArrowUp") setIndex(Math.max(selected - 1, 0));
                        else if (event.key === "Enter") go(all[selected]);
                        else return;
                        event.preventDefault();
                    }}
                    className="h-12 w-full border-b bg-transparent px-4 text-[15px] placeholder:text-faint focus:outline-none"
                />
                <ul id="palette-list" role="listbox" className="max-h-[50dvh] overflow-y-auto p-1.5">
                    {all.map((item, i) => (
                        <React.Fragment key={item.key}>
                            {item.group !== all[i - 1]?.group && (
                                <li role="presentation" className="px-2.5 pb-1 pt-2 text-xs text-faint">
                                    {item.group}
                                </li>
                            )}
                            <li
                                id={`palette-${i}`}
                                role="option"
                                aria-selected={i === selected}
                                ref={i === selected ? scrollIntoView : undefined}
                                onMouseMove={() => i !== selected && setIndex(i)}
                                onClick={() => go(item)}
                                className={cx(
                                    "flex cursor-pointer items-baseline gap-3 rounded-md px-2.5 py-1.5",
                                    i === selected && "bg-sunken",
                                )}
                            >
                                <span className="truncate">{item.label}</span>
                                {item.detail && (
                                    <span className="ml-auto truncate text-xs text-faint">
                                        {item.detail}
                                    </span>
                                )}
                            </li>
                        </React.Fragment>
                    ))}
                    {all.length === 0 && (
                        <li className="px-2.5 py-6 text-center text-muted">Nothing matches.</li>
                    )}
                </ul>
            </>
        );
    };
    return repository ? (
        <CodeItems id={repository.id} query={trimmed}>
            {render}
        </CodeItems>
    ) : (
        render([])
    );
}

const scrollIntoView = (element: HTMLElement | null) =>
    element?.scrollIntoView({ block: "nearest" });

/** Keyboard navigation, opened with Ctrl+K or Cmd+K. */
export function CommandPalette() {
    const ref = React.useRef<HTMLDialogElement>(null);
    const [open, setOpen] = React.useState(false);

    React.useEffect(() => {
        const show = () => setOpen(true);
        const onKey = (event: KeyboardEvent) => {
            if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
                event.preventDefault();
                setOpen((value) => !value);
            }
        };
        window.addEventListener(OPEN_EVENT, show);
        window.addEventListener("keydown", onKey);
        return () => {
            window.removeEventListener(OPEN_EVENT, show);
            window.removeEventListener("keydown", onKey);
        };
    }, []);
    React.useEffect(() => {
        if (open) ref.current?.showModal();
        else ref.current?.close();
    }, [open]);

    return (
        <dialog
            ref={ref}
            aria-label="Go to"
            onClose={() => setOpen(false)}
            onClick={(event) => event.target === ref.current && setOpen(false)}
            className="mx-auto mt-[12vh] w-[min(36rem,calc(100vw-2rem))] overflow-hidden rounded-lg border border-line-strong bg-surface p-0 text-ink shadow-2xl shadow-black/25 backdrop:bg-black/45 open:animate-appear"
        >
            {open && <PaletteBody close={() => setOpen(false)} />}
        </dialog>
    );
}

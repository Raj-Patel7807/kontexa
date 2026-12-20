"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Search, X } from "lucide-react";
import { count, cx, fileHref, lineRange, parseLines } from "@/lib/format";
import { useFile, useFiles, useGet, useSymbol, useSymbols } from "@/lib/queries";
import type { CodeSymbol, Relation, SearchResponse, SourceFile } from "@/lib/types";
import { CodeView } from "@/components/code-view";
import { CopyButton } from "@/components/copy-button";
import { ButtonLink, IconButton } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { EmptyState, ErrorState, Skeleton, WorkingBar } from "@/components/ui/states";
import { FileTree } from "./file-tree";
import { useStudioRepository } from "./shell";

/** Search results for a question or identifier, with the matching lines. */
function SearchResults({ id, query }: { id: string; query: string }) {
    const search = useGet<SearchResponse>(
        ["repository", id, "search", query],
        `/repositories/${id}/search`,
        { query: { q: query }, staleTime: 300_000 },
    );
    if (search.error) return <ErrorState error={search.error} onRetry={() => void search.refetch()} />;
    if (!search.data) {
        return (
            <div className="p-6">
                <WorkingBar label="Searching" />
            </div>
        );
    }
    const { results, degraded } = search.data;
    return (
        <div className="min-h-0 flex-1 overflow-y-auto p-4 sm:p-6">
            <h1 className="font-semibold">
                {results.length === 0 ? "No results" : count(results.length, "result")} for “{query}”
            </h1>
            {degraded && (
                <p className="mt-1 text-[13px] text-warn">
                    Semantic search is unavailable right now. These are text and symbol matches.
                </p>
            )}
            <ul className="mt-4 space-y-4">
                {results.map((hit) => (
                    <li
                        key={`${hit.path}:${hit.start_line}`}
                        className="overflow-hidden rounded-md border bg-surface"
                    >
                        <Link
                            href={fileHref(id, hit.path, hit.start_line, hit.end_line)}
                            className="flex flex-wrap items-baseline gap-x-3 border-b px-3 py-2 hover:bg-sunken"
                        >
                            <span className="font-mono text-[13px]">
                                {hit.path}:{lineRange(hit.start_line, hit.end_line)}
                            </span>
                            {hit.symbol && <span className="text-[13px] text-muted">{hit.symbol}</span>}
                            <span className="ml-auto text-xs text-faint">{hit.reasons.join(", ")}</span>
                        </Link>
                        <CodeView
                            code={hit.content.split("\n").slice(0, 14).join("\n")}
                            language={hit.language}
                            firstLine={hit.start_line}
                        />
                    </li>
                ))}
            </ul>
        </div>
    );
}

function Relations({ id, title, items }: { id: string; title: string; items: Relation[] }) {
    if (items.length === 0) return null;
    return (
        <section>
            <h3 className="mb-1 text-[13px] font-medium">{title}</h3>
            <ul className="space-y-0.5">
                {items.map((item, i) => (
                    <li key={i}>
                        <Link
                            href={fileHref(id, item.path, item.line)}
                            className="block rounded-sm py-0.5 text-[13px] hover:underline"
                        >
                            <span className="break-all font-mono">{item.name}</span>
                            <span className="block truncate text-xs text-faint">
                                {item.path}:{item.line}
                                {item.confidence < 0.7 && ", probable match"}
                            </span>
                        </Link>
                    </li>
                ))}
            </ul>
        </section>
    );
}

function PathList({ id, title, paths }: { id: string; title: string; paths: string[] }) {
    if (paths.length === 0) return null;
    return (
        <section>
            <h3 className="mb-1 text-[13px] font-medium">{title}</h3>
            <ul>
                {paths.map((path) => (
                    <li key={path}>
                        <Link
                            href={fileHref(id, path)}
                            className="block truncate py-0.5 text-[13px] text-muted hover:text-ink hover:underline"
                            title={path}
                        >
                            {path}
                        </Link>
                    </li>
                ))}
            </ul>
        </section>
    );
}

/** The innermost symbol that contains the first marked line. */
function symbolAt(symbols: CodeSymbol[], line?: number): CodeSymbol | undefined {
    if (line === undefined) return undefined;
    return symbols
        .filter((s) => s.start_line <= line && line <= s.end_line)
        .sort((a, b) => a.end_line - a.start_line - (b.end_line - b.start_line))[0];
}

function Outline({ id, file, line }: { id: string; file: SourceFile; line?: number }) {
    const active = symbolAt(file.symbols, line);
    const detail = useSymbol(id, active?.id ?? null);
    const depth = new Map<string, number>();
    for (const s of file.symbols) depth.set(s.id, s.parent_id ? (depth.get(s.parent_id) ?? 0) + 1 : 0);
    return (
        <aside
            aria-label="File outline"
            className="hidden w-72 shrink-0 space-y-5 overflow-y-auto border-l bg-surface p-4 xl:block"
        >
            {active && (
                <section className="space-y-4 border-b pb-5">
                    <div>
                        <h2 className="break-all font-mono text-[13px] font-medium">
                            {active.qualified_name}
                        </h2>
                        <p className="text-[13px] text-muted">
                            {active.kind}, lines {lineRange(active.start_line, active.end_line)}
                        </p>
                        {active.docstring && (
                            <p className="mt-1.5 line-clamp-4 text-[13px]">{active.docstring}</p>
                        )}
                    </div>
                    {detail.isLoading && <Skeleton rows={3} />}
                    {detail.data && (
                        <>
                            <Relations id={id} title="Called by" items={detail.data.callers} />
                            <Relations id={id} title="Calls" items={detail.data.callees} />
                        </>
                    )}
                </section>
            )}
            {file.symbols.length > 0 && (
                <section>
                    <h3 className="mb-1 text-[13px] font-medium">In this file</h3>
                    <ul>
                        {file.symbols.map((s) => (
                            <li key={s.id}>
                                <Link
                                    href={fileHref(id, file.path, s.start_line, s.end_line)}
                                    style={{ paddingLeft: (depth.get(s.id) ?? 0) * 12 }}
                                    className={cx(
                                        "flex gap-2 py-0.5 text-[13px] hover:text-ink",
                                        s.id === active?.id ? "font-medium text-ink" : "text-muted",
                                    )}
                                >
                                    <span className="truncate font-mono">{s.name}</span>
                                    <span className="ml-auto text-faint">{s.start_line}</span>
                                </Link>
                            </li>
                        ))}
                    </ul>
                </section>
            )}
            <PathList id={id} title="Imports" paths={file.imports} />
            <PathList id={id} title="Imported by" paths={file.imported_by} />
            {file.packages.length > 0 && (
                <section>
                    <h3 className="mb-1 text-[13px] font-medium">Packages</h3>
                    <p className="text-[13px] text-muted">{file.packages.join(", ")}</p>
                </section>
            )}
        </aside>
    );
}

function FileView({ id, path, lines }: { id: string; path: string; lines?: [number, number] }) {
    const router = useRouter();
    const file = useFile(id, path);
    if (file.error) return <ErrorState error={file.error} onRetry={() => void file.refetch()} />;
    if (!file.data) return <Skeleton rows={12} className="flex-1 p-6" />;
    const active = symbolAt(file.data.symbols, lines?.[0]);
    const query = new URLSearchParams({ path });
    if (active) query.set("symbol", active.id);
    return (
        <div className="flex min-h-0 min-w-0 flex-1">
            <div className="flex min-w-0 flex-1 flex-col">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b bg-surface px-3 py-1.5">
                    <h1 className="min-w-0 flex-1 basis-40 truncate font-mono text-[13px]" title={path}>
                        {path}
                        <span className="ml-3 font-sans text-faint">
                            {count(file.data.line_count, "line")}
                        </span>
                    </h1>
                    <span className="flex items-center gap-1">
                        <ButtonLink size="sm" variant="ghost" href={`/repositories/${id}/explain?${query}`}>
                            Explain
                        </ButtonLink>
                        <ButtonLink size="sm" variant="ghost" href={`/repositories/${id}/bugs?${query}`}>
                            Find bugs
                        </ButtonLink>
                        <ButtonLink size="sm" variant="ghost" href={`/repositories/${id}/tests?${query}`}>
                            Write tests
                        </ButtonLink>
                        <CopyButton text={file.data.content} label="Copy file" />
                    </span>
                </div>
                <CodeView
                    className="min-h-0 flex-1"
                    code={file.data.content}
                    language={file.data.language}
                    marked={lines}
                    scrollToMarked
                    onSelectLine={(line) => router.replace(fileHref(id, path, line), { scroll: false })}
                />
            </div>
            <Outline id={id} file={file.data} line={lines?.[0]} />
        </div>
    );
}

/** What a newcomer should look at first. */
function Start({ id, onSearch }: { id: string; onSearch: (query: string) => void }) {
    const repo = useStudioRepository();
    const symbols = useSymbols(id, "");
    const central = symbols.data?.filter((s) => !/(^|\/)(tests?|__tests__|spec)\//.test(s.path));
    return (
        <div className="min-h-0 flex-1 overflow-y-auto">
            <div className="mx-auto max-w-2xl px-5 py-10 sm:py-14">
                <h1 className="text-2xl font-semibold tracking-tight">{repo.full_name}</h1>
                {repo.description && <p className="mt-1.5 text-muted">{repo.description}</p>}
                {repo.index_warning && (
                    <p className="mt-3 text-[13px] text-warn">{repo.index_warning}</p>
                )}
                <form
                    className="relative mt-7"
                    onSubmit={(event) => {
                        event.preventDefault();
                        onSearch(String(new FormData(event.currentTarget).get("q") ?? ""));
                    }}
                >
                    <Search size={16} className="absolute left-3 top-3 text-faint" />
                    <Input
                        name="q"
                        aria-label="Search the code"
                        placeholder="Search by meaning, name or text"
                        className="h-10 pl-9"
                    />
                </form>
                {central && central.length > 0 && (
                    <section className="mt-9">
                        <h2 className="font-semibold">Most used in this codebase</h2>
                        <p className="text-[13px] text-muted">
                            Ranked by how much other code depends on them.
                        </p>
                        <ul className="mt-3 divide-y rounded-md border bg-surface">
                            {central.slice(0, 10).map((s) => (
                                <li key={s.id}>
                                    <Link
                                        href={fileHref(id, s.path, s.start_line, s.end_line)}
                                        className="flex flex-wrap items-baseline justify-between gap-x-4 px-3 py-2 hover:bg-sunken"
                                    >
                                        <span className="font-mono text-[13px]">{s.qualified_name}</span>
                                        <span className="truncate text-[13px] text-faint">
                                            {s.path}:{s.start_line}
                                        </span>
                                    </Link>
                                </li>
                            ))}
                        </ul>
                    </section>
                )}
            </div>
        </div>
    );
}

export function Explorer() {
    const { id } = useStudioRepository();
    const router = useRouter();
    const params = useSearchParams();
    const files = useFiles(id);
    const path = params.get("path");
    const query = params.get("q")?.trim() ?? "";
    const start = params.get("lines");
    const lines = React.useMemo(() => parseLines(start), [start]);
    const [showTree, setShowTree] = React.useState(false);

    const search = (text: string) => {
        if (text.trim()) {
            router.push(`/repositories/${id}?${new URLSearchParams({ q: text.trim() })}`);
        }
    };
    const open = (next: string) => {
        setShowTree(false);
        router.push(fileHref(id, next));
    };
    if (files.data?.length === 0) {
        return (
            <EmptyState title="No source files">
                This branch has no files that Kontexa can read.
            </EmptyState>
        );
    }
    return (
        <div className="flex min-h-0 flex-1 flex-col md:flex-row">
            <button
                type="button"
                className="border-b bg-surface px-4 py-2 text-left text-[13px] font-medium md:hidden"
                aria-expanded={showTree}
                onClick={() => setShowTree(!showTree)}
            >
                {showTree ? "Hide files" : "Browse files"}
            </button>
            <aside
                className={cx(
                    "w-full shrink-0 flex-col border-r bg-surface md:flex md:w-64",
                    showTree ? "flex min-h-0 flex-1 md:flex-none" : "hidden",
                )}
            >
                <form
                    key={query}
                    className="relative p-2"
                    onSubmit={(event) => {
                        event.preventDefault();
                        setShowTree(false);
                        search(String(new FormData(event.currentTarget).get("q") ?? ""));
                    }}
                >
                    <Input
                        name="q"
                        defaultValue={query}
                        aria-label="Search the code"
                        placeholder="Search the code"
                        className="h-8 px-2.5 text-[13px]"
                    />
                    {query && (
                        <IconButton
                            label="Clear search"
                            className="absolute right-2.5 top-2.5 h-7 w-7"
                            onClick={() => router.push(`/repositories/${id}`)}
                        >
                            <X size={14} />
                        </IconButton>
                    )}
                </form>
                <div className="min-h-0 flex-1 overflow-auto">
                    {files.data ? (
                        <FileTree files={files.data} selected={path} onSelect={open} />
                    ) : files.error ? (
                        <ErrorState error={files.error} onRetry={() => void files.refetch()} />
                    ) : (
                        <Skeleton rows={10} className="p-3" />
                    )}
                </div>
            </aside>
            <div className={cx("min-h-0 min-w-0 flex-1 md:flex", showTree ? "hidden" : "flex")}>
                {path ? (
                    <FileView key={path} id={id} path={path} lines={lines} />
                ) : query ? (
                    <SearchResults id={id} query={query} />
                ) : (
                    <Start id={id} onSearch={search} />
                )}
            </div>
        </div>
    );
}

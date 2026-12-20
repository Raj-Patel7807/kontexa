"use client";

import * as React from "react";
import { lineRange } from "@/lib/format";
import { useFile, useFiles } from "@/lib/queries";
import type { AnalysisTarget } from "@/lib/types";
import { Field, Input, Select } from "@/components/ui/field";

/** Choose a file and, optionally, one symbol in it. */
export function CodeTargetPicker({
    repositoryId,
    value,
    onChange,
}: {
    repositoryId: string;
    value: AnalysisTarget;
    onChange: (value: AnalysisTarget) => void;
}) {
    const files = useFiles(repositoryId);
    const [text, setText] = React.useState(value.path ?? "");
    const [open, setOpen] = React.useState(false);
    const [index, setIndex] = React.useState(0);
    const file = useFile(repositoryId, value.path ?? null);
    const listId = React.useId();

    const words = text.toLowerCase().split(/\s+/);
    const matches = (files.data ?? [])
        .filter((f) => words.every((word) => f.path.toLowerCase().includes(word)))
        .slice(0, 50);
    const pick = (path: string) => {
        setText(path);
        setOpen(false);
        onChange({ path });
    };
    return (
        <div className="space-y-3">
            <Field label="File">
                {(props) => (
                    <div className="relative">
                        <Input
                            {...props}
                            role="combobox"
                            aria-expanded={open}
                            aria-controls={listId}
                            autoComplete="off"
                            placeholder="Type part of a path"
                            value={text}
                            onFocus={() => setOpen(true)}
                            onBlur={() => setOpen(false)}
                            onChange={(event) => {
                                setText(event.target.value);
                                setIndex(0);
                                setOpen(true);
                                if (value.path) onChange({});
                            }}
                            onKeyDown={(event) => {
                                if (event.key === "ArrowDown") {
                                    setIndex(Math.min(index + 1, matches.length - 1));
                                } else if (event.key === "ArrowUp") {
                                    setIndex(Math.max(index - 1, 0));
                                } else if (event.key === "Enter" && open && matches[index]) {
                                    pick(matches[index].path);
                                } else if (event.key === "Escape") {
                                    setOpen(false);
                                } else return;
                                event.preventDefault();
                            }}
                            className="font-mono text-[13px]"
                        />
                        {open && (
                            <ul
                                id={listId}
                                role="listbox"
                                className="absolute inset-x-0 top-full z-20 mt-1 max-h-64 overflow-y-auto rounded-md border border-line-strong bg-surface py-1 shadow-lg shadow-black/10"
                            >
                                {matches.map((f, i) => (
                                    <li
                                        key={f.path}
                                        role="option"
                                        aria-selected={i === index}
                                        title={f.path}
                                        // Before blur closes the list.
                                        onMouseDown={(event) => {
                                            event.preventDefault();
                                            pick(f.path);
                                        }}
                                        className={`cursor-pointer truncate px-2.5 py-1 font-mono text-[13px] hover:bg-sunken ${i === index ? "bg-sunken" : ""}`}
                                    >
                                        {f.path}
                                    </li>
                                ))}
                                {matches.length === 0 && (
                                    <li className="px-2.5 py-1 text-[13px] text-muted">
                                        {files.isLoading ? "Loading files" : "No file matches."}
                                    </li>
                                )}
                            </ul>
                        )}
                    </div>
                )}
            </Field>
            {file.data && file.data.symbols.length > 0 && (
                <Field label="Part of the file">
                    {(props) => (
                        <Select
                            {...props}
                            value={value.symbol_id ?? ""}
                            onChange={(event) => {
                                const symbol = file.data!.symbols.find((s) => s.id === event.target.value);
                                onChange({
                                    path: value.path,
                                    symbol_id: symbol?.id,
                                    symbol: symbol?.qualified_name,
                                });
                            }}
                        >
                            <option value="">Whole file</option>
                            {file.data.symbols.map((s) => (
                                <option key={s.id} value={s.id}>
                                    {s.qualified_name} ({lineRange(s.start_line, s.end_line)})
                                </option>
                            ))}
                        </Select>
                    )}
                </Field>
            )}
        </div>
    );
}

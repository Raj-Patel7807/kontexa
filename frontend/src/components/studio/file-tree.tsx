"use client";

import * as React from "react";
import { ChevronRight } from "lucide-react";
import { cx } from "@/lib/format";
import { buildTree, type TreeNode } from "@/lib/tree";
import type { FileEntry } from "@/lib/types";

function Node({
    node,
    depth,
    selected,
    onSelect,
}: {
    node: TreeNode;
    depth: number;
    selected: string | null;
    onSelect: (path: string) => void;
}) {
    const holdsSelected = selected?.startsWith(`${node.path}/`) ?? false;
    const [toggled, setToggled] = React.useState<boolean | null>(null);
    const open = toggled ?? (holdsSelected || (depth === 0 && node.name === "src"));
    const row = cx(
        "flex h-6 w-full items-center gap-1 whitespace-nowrap pr-3 text-left text-[13px] hover:bg-sunken",
        node.path === selected ? "bg-sunken font-medium text-ink" : "text-muted",
    );
    const indent = { paddingLeft: depth * 12 + (node.children ? 8 : 26) };
    if (!node.children) {
        return (
            <li>
                <button
                    type="button"
                    className={row}
                    style={indent}
                    aria-current={node.path === selected || undefined}
                    onClick={() => onSelect(node.path)}
                >
                    {node.name}
                </button>
            </li>
        );
    }
    return (
        <li>
            <button
                type="button"
                className={row}
                style={indent}
                aria-expanded={open}
                onClick={() => setToggled(!open)}
            >
                <ChevronRight size={14} className={cx("shrink-0", open && "rotate-90")} />
                {node.name}
            </button>
            {open && (
                <ul>
                    {node.children.map((child) => (
                        <Node
                            key={child.path}
                            node={child}
                            depth={depth + 1}
                            selected={selected}
                            onSelect={onSelect}
                        />
                    ))}
                </ul>
            )}
        </li>
    );
}

export function FileTree({
    files,
    selected,
    onSelect,
}: {
    files: FileEntry[];
    selected: string | null;
    onSelect: (path: string) => void;
}) {
    const tree = React.useMemo(() => buildTree(files), [files]);
    return (
        <ul aria-label="Files" className="w-max min-w-full pb-4">
            {tree.map((node) => (
                <Node key={node.path} node={node} depth={0} selected={selected} onSelect={onSelect} />
            ))}
        </ul>
    );
}

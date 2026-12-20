/** Build a folder tree from file paths. */

import type { FileEntry } from "./types";

export interface TreeNode {
    name: string;
    path: string;
    children?: TreeNode[];
}

/** Folders first, both sorted by name. Chains of single folders are joined ("src/app"). */
export function buildTree(files: Pick<FileEntry, "path">[]): TreeNode[] {
    const root: TreeNode = { name: "", path: "", children: [] };
    const folders = new Map<string, TreeNode>([["", root]]);
    for (const { path } of files) {
        const parts = path.split("/");
        let parent = root;
        for (let depth = 1; depth < parts.length; depth++) {
            const folderPath = parts.slice(0, depth).join("/");
            let folder = folders.get(folderPath);
            if (!folder) {
                folder = { name: parts[depth - 1], path: folderPath, children: [] };
                folders.set(folderPath, folder);
                parent.children!.push(folder);
            }
            parent = folder;
        }
        parent.children!.push({ name: parts[parts.length - 1], path });
    }
    return arrange(root.children!);
}

function arrange(nodes: TreeNode[]): TreeNode[] {
    return nodes
        .map((node) => {
            if (!node.children) return node;
            let current = node;
            let name = node.name;
            while (current.children!.length === 1 && current.children![0].children) {
                current = current.children![0];
                name += `/${current.name}`;
            }
            return { name, path: current.path, children: arrange(current.children!) };
        })
        .sort(
            (a, b) =>
                Number(Boolean(b.children)) - Number(Boolean(a.children)) ||
                a.name.localeCompare(b.name),
        );
}

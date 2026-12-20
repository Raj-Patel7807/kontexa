/** Parse unified diffs for display. */

export interface DiffLine {
    type: "add" | "del" | "context" | "hunk";
    text: string;
    oldLine?: number;
    newLine?: number;
}

export interface DiffFile {
    path: string;
    status: "added" | "deleted" | "modified";
    additions: number;
    deletions: number;
    lines: DiffLine[];
}

export function parseDiff(diff: string): DiffFile[] {
    const files: DiffFile[] = [];
    let file: DiffFile | undefined;
    let oldLine = 0;
    let newLine = 0;
    let oldLeft = 0;
    let newLeft = 0;
    const start = (path: string) => {
        file = { path, status: "modified", additions: 0, deletions: 0, lines: [] };
        files.push(file);
        return file;
    };

    for (const raw of diff.replace(/\r\n/g, "\n").split("\n")) {
        if (oldLeft <= 0 && newLeft <= 0) {
            const header = /^diff --git "?a\/(.+?)"? "?b\/(.+?)"?$/.exec(raw);
            const hunk = /^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@/.exec(raw);
            if (header) {
                start(header[2]);
            } else if (raw.startsWith("--- ")) {
                if (!file || file.lines.length > 0) start(cleanPath(raw) ?? "");
                else if (cleanPath(raw) === null) file.status = "added";
                if (file && cleanPath(raw) === null) file.status = "added";
            } else if (raw.startsWith("+++ ") && file) {
                const path = cleanPath(raw);
                if (path === null) file.status = "deleted";
                else file.path = path;
            } else if (hunk && file) {
                oldLine = Number(hunk[1]);
                oldLeft = Number(hunk[2] ?? 1);
                newLine = Number(hunk[3]);
                newLeft = Number(hunk[4] ?? 1);
                file.lines.push({ type: "hunk", text: raw });
            }
            continue;
        }
        if (!file || raw.startsWith("\\")) continue;
        const text = raw.slice(1);
        if (raw.startsWith("+")) {
            file.lines.push({ type: "add", text, newLine: newLine++ });
            file.additions++;
            newLeft--;
        } else if (raw.startsWith("-")) {
            file.lines.push({ type: "del", text, oldLine: oldLine++ });
            file.deletions++;
            oldLeft--;
        } else {
            file.lines.push({ type: "context", text, oldLine: oldLine++, newLine: newLine++ });
            oldLeft--;
            newLeft--;
        }
    }
    return files.filter((f) => f.path);
}

function cleanPath(header: string): string | null {
    const path = header.slice(4).split("\t")[0].trim();
    return path === "/dev/null" ? null : path.replace(/^[ab]\//, "");
}

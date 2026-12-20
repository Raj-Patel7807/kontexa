/** Small formatting helpers. */

const RELATIVE = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
    ["year", 31_536_000],
    ["month", 2_592_000],
    ["week", 604_800],
    ["day", 86_400],
    ["hour", 3600],
    ["minute", 60],
];

/** "3 hours ago", "yesterday", "just now". */
export function timeAgo(value: string, now = Date.now()): string {
    const seconds = (new Date(value).getTime() - now) / 1000;
    for (const [unit, size] of UNITS) {
        if (Math.abs(seconds) >= size) return RELATIVE.format(Math.round(seconds / size), unit);
    }
    return "just now";
}

export function count(value: number, singular: string, plural = `${singular}s`): string {
    return `${value.toLocaleString("en")} ${value === 1 ? singular : plural}`;
}

export function duration(ms: number): string {
    return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

export function lineRange(start: number, end: number): string {
    return start === end ? `${start}` : `${start}–${end}`;
}

export function fileName(path: string): string {
    return path.slice(path.lastIndexOf("/") + 1);
}

/** Join class names, skipping falsy values. */
export function cx(...names: (string | false | null | undefined)[]): string {
    return names.filter(Boolean).join(" ");
}

/** Link to a file in the explorer, with optional lines. */
export function fileHref(repositoryId: string, path: string, start?: number, end?: number): string {
    const query = new URLSearchParams({ path });
    if (start) query.set("lines", end && end !== start ? `${start}-${end}` : `${start}`);
    return `/repositories/${repositoryId}?${query}`;
}

/** Parse "12-20" or "12" from a URL. */
export function parseLines(value: string | null): [number, number] | undefined {
    const match = /^(\d+)(?:-(\d+))?$/.exec(value ?? "");
    if (!match) return undefined;
    const start = Number(match[1]);
    return [start, Math.max(start, Number(match[2] ?? start))];
}

/** Only paths on this site are followed after sign-in. */
export function safeNext(value: string | null | undefined): string {
    return value && /^\/(?![/\\])/.test(value) ? value : "/dashboard";
}

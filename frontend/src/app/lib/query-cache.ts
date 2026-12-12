/**
 * In-memory cache for API reads, shared by every page in the tab.
 *
 * Pages show the last data they had at once and refresh it in the background
 * (stale-while-revalidate). Identical requests in flight are shared. Writes update the cache
 * directly or invalidate a key prefix so the next read refetches. The cache never leaves memory
 * and is cleared on sign-out, so one user's data is never shown to another.
 */

export type QueryKey = readonly (string | number)[];

export interface QueryEntry<T = unknown> {
    readonly data: T | undefined;
    readonly error: unknown;
    /** When data last arrived from the server (ms). 0 means stale: refetch on next read. */
    readonly updatedAt: number;
    readonly fetching: boolean;
}

interface InternalEntry {
    entry: QueryEntry;
    promise: Promise<unknown> | null;
    /** Bumped by local writes, so a response requested before the write cannot overwrite it. */
    version: number;
}

const EMPTY: QueryEntry = Object.freeze({ data: undefined, error: undefined, updatedAt: 0, fetching: false });

const entries = new Map<string, InternalEntry>();
const listeners = new Map<string, Set<() => void>>();
/** Bumped by clearQueryCache so responses for a previous session are dropped. */
let generation = 0;

export function hashKey(key: QueryKey): string {
    return JSON.stringify(key);
}

function notify(hash: string): void {
    listeners.get(hash)?.forEach((listener) => listener());
}

function update(hash: string, patch: Partial<QueryEntry>, bumpVersion = false): void {
    const current = entries.get(hash) ?? { entry: EMPTY, promise: null, version: 0 };
    current.entry = Object.freeze({ ...current.entry, ...patch });
    if (bumpVersion) current.version += 1;
    entries.set(hash, current);
    notify(hash);
}

/** The current snapshot for a key; the same object until the entry changes. */
export function getQueryEntry<T>(key: QueryKey): QueryEntry<T> {
    return (entries.get(hashKey(key))?.entry ?? EMPTY) as QueryEntry<T>;
}

export function getQueryData<T>(key: QueryKey): T | undefined {
    return getQueryEntry<T>(key).data;
}

export function subscribeQuery(key: QueryKey, listener: () => void): () => void {
    const hash = hashKey(key);
    let set = listeners.get(hash);
    if (!set) {
        set = new Set();
        listeners.set(hash, set);
    }
    set.add(listener);
    return () => {
        set.delete(listener);
        if (set.size === 0) listeners.delete(hash);
    };
}

export function isStale(entry: QueryEntry, staleMs: number, now = Date.now()): boolean {
    return entry.updatedAt === 0 || now - entry.updatedAt > staleMs;
}

/**
 * Load a key from the server. A request already in flight for the key is reused. On failure the
 * previous data stays and the error is recorded; the returned promise rejects.
 */
export function fetchQuery<T>(key: QueryKey, fetcher: () => Promise<T>): Promise<T> {
    const hash = hashKey(key);
    const existing = entries.get(hash);
    if (existing?.promise) return existing.promise as Promise<T>;

    const startedGeneration = generation;
    const startedVersion = existing?.version ?? 0;
    const promise = fetcher().then(
        (data) => {
            const current = entries.get(hash);
            if (generation === startedGeneration && current?.promise === promise) {
                current.promise = null;
                if (current.version === startedVersion) {
                    update(hash, { data, error: undefined, updatedAt: Date.now(), fetching: false });
                } else {
                    // A local write happened meanwhile; keep it and refetch on the next read.
                    update(hash, { fetching: false, updatedAt: 0 });
                }
            }
            return data;
        },
        (error: unknown) => {
            const current = entries.get(hash);
            if (generation === startedGeneration && current?.promise === promise) {
                current.promise = null;
                update(hash, { error, fetching: false });
            }
            throw error;
        },
    );
    const current = entries.get(hash) ?? { entry: EMPTY, promise: null, version: 0 };
    current.promise = promise;
    entries.set(hash, current);
    update(hash, { fetching: true });
    return promise;
}

/** Fetch only when there is no fresh data. Errors are swallowed: this is for warming the cache. */
export function prefetchQuery<T>(key: QueryKey, fetcher: () => Promise<T>, staleMs = 30_000): void {
    if (!isStale(getQueryEntry(key), staleMs)) return;
    fetchQuery(key, fetcher).catch(() => undefined);
}

/** Write data for a key (after a create, rename or delete). Pass a function to derive it. */
export function setQueryData<T>(
    key: QueryKey,
    value: T | undefined | ((previous: T | undefined) => T | undefined),
): void {
    const hash = hashKey(key);
    const previous = entries.get(hash)?.entry.data as T | undefined;
    const data =
        typeof value === "function" ? (value as (previous: T | undefined) => T | undefined)(previous) : value;
    update(hash, { data, error: undefined, updatedAt: Date.now() }, true);
}

/** Mark every key that starts with `prefix` as stale; mounted readers refetch. */
export function invalidateQueries(prefix: QueryKey): void {
    for (const [hash, internal] of entries) {
        const key = JSON.parse(hash) as QueryKey;
        if (prefix.every((part, i) => key[i] === part)) {
            internal.entry = Object.freeze({ ...internal.entry, updatedAt: 0 });
            notify(hash);
        }
    }
}

/** Drop everything (sign-out, session change). Responses still in flight are discarded. */
export function clearQueryCache(): void {
    generation += 1;
    const hashes = [...entries.keys()];
    entries.clear();
    hashes.forEach(notify);
}

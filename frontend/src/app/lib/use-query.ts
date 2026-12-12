"use client";

import * as React from "react";
import {
    QueryEntry,
    QueryKey,
    fetchQuery,
    getQueryEntry,
    hashKey,
    isStale,
    subscribeQuery,
} from "@/app/lib/query-cache";

export interface QueryDescriptor<T> {
    key: QueryKey;
    fetch: () => Promise<T>;
}

export interface UseQueryResult<T> {
    data: T | undefined;
    error: unknown;
    /** True only when there is nothing to show yet; cached data shows at once while it refreshes. */
    isLoading: boolean;
    /** A request for this key is in flight (first load or background refresh). */
    isFetching: boolean;
    refetch: () => Promise<T | undefined>;
}

const EMPTY_ENTRY: QueryEntry = { data: undefined, error: undefined, updatedAt: 0, fetching: false };

/**
 * Read a cached query and keep it fresh. Pass null while a required id is missing.
 * Refetches when the data is older than `staleMs`, when it was invalidated, and when the tab
 * regains focus.
 */
export function useQuery<T>(query: QueryDescriptor<T> | null, staleMs = 30_000): UseQueryResult<T> {
    const key = query?.key ?? null;
    const hash = key ? hashKey(key) : null;
    const fetcherRef = React.useRef(query?.fetch);
    React.useEffect(() => {
        fetcherRef.current = query?.fetch;
    });

    const subscribe = React.useCallback(
        (onChange: () => void) => (key ? subscribeQuery(key, onChange) : () => undefined),
        // The hash identifies the key; the array itself is rebuilt on every render.
        // eslint-disable-next-line react-hooks/exhaustive-deps
        [hash],
    );
    const getSnapshot = React.useCallback(
        () => (key ? getQueryEntry<T>(key) : (EMPTY_ENTRY as QueryEntry<T>)),
        // eslint-disable-next-line react-hooks/exhaustive-deps
        [hash],
    );
    const entry = React.useSyncExternalStore(subscribe, getSnapshot, getSnapshot);

    const refetch = React.useCallback(async () => {
        const fetcher = fetcherRef.current;
        if (!key || !fetcher) return undefined;
        try {
            return await fetchQuery(key, fetcher);
        } catch {
            return undefined; // The error is on the entry; callers render it from there.
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [hash]);

    // Load when missing, stale or invalidated. Errors stop the loop until refetch or focus.
    const needsLoad = key !== null && !entry.fetching && entry.error === undefined && isStale(entry, staleMs);
    React.useEffect(() => {
        if (needsLoad) void refetch();
    }, [needsLoad, refetch, entry.updatedAt]);

    React.useEffect(() => {
        if (!key) return;
        const onFocus = () => {
            if (document.visibilityState === "visible" && isStale(getQueryEntry(key), staleMs)) void refetch();
        };
        window.addEventListener("focus", onFocus);
        document.addEventListener("visibilitychange", onFocus);
        return () => {
            window.removeEventListener("focus", onFocus);
            document.removeEventListener("visibilitychange", onFocus);
        };
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [hash, staleMs, refetch]);

    return {
        data: entry.data,
        error: entry.error,
        isLoading: key !== null && entry.data === undefined && entry.error === undefined,
        isFetching: entry.fetching,
        refetch,
    };
}

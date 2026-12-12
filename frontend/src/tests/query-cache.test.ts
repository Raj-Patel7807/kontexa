import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import {
    clearQueryCache,
    fetchQuery,
    getQueryData,
    getQueryEntry,
    invalidateQueries,
    isStale,
    prefetchQuery,
    setQueryData,
    subscribeQuery,
} from "../app/lib/query-cache.ts";

afterEach(() => clearQueryCache());

function deferred<T>() {
    let resolve!: (value: T) => void;
    let reject!: (error: unknown) => void;
    const promise = new Promise<T>((res, rej) => {
        resolve = res;
        reject = rej;
    });
    return { promise, resolve, reject };
}

test("concurrent reads of one key share a single request", async () => {
    let calls = 0;
    const fetcher = async () => {
        calls += 1;
        return ["a"];
    };
    const [first, second] = await Promise.all([fetchQuery(["docs", 1], fetcher), fetchQuery(["docs", 1], fetcher)]);
    assert.equal(calls, 1);
    assert.deepEqual(first, ["a"]);
    assert.equal(first, second);
    assert.deepEqual(getQueryData(["docs", 1]), ["a"]);
});

test("a failed refresh keeps the previous data and records the error", async () => {
    await fetchQuery(["list"], async () => [1, 2]);
    await assert.rejects(fetchQuery(["list"], async () => Promise.reject(new Error("offline"))));
    const entry = getQueryEntry<number[]>(["list"]);
    assert.deepEqual(entry.data, [1, 2]);
    assert.equal((entry.error as Error).message, "offline");
    assert.equal(entry.fetching, false);
});

test("a local write made while a request is in flight is not overwritten", async () => {
    const pending = deferred<string[]>();
    const request = fetchQuery(["docs"], () => pending.promise);
    setQueryData<string[]>(["docs"], ["after-delete"]);
    pending.resolve(["stale-server-copy"]);
    await request;
    const entry = getQueryEntry<string[]>(["docs"]);
    assert.deepEqual(entry.data, ["after-delete"]);
    assert.ok(isStale(entry, 60_000), "marked stale so the next read refetches");
});

test("setQueryData derives from the previous value", () => {
    setQueryData<number[]>(["n"], [1]);
    setQueryData<number[]>(["n"], (prev) => [...(prev ?? []), 2]);
    assert.deepEqual(getQueryData(["n"]), [1, 2]);
});

test("invalidateQueries marks every key under the prefix stale and notifies readers", async () => {
    await fetchQuery(["docs", "ws1", "p1"], async () => 1);
    await fetchQuery(["docs", "ws1", "p2"], async () => 2);
    await fetchQuery(["docs", "ws2", "p1"], async () => 3);
    let notified = 0;
    const unsubscribe = subscribeQuery(["docs", "ws1", "p1"], () => {
        notified += 1;
    });
    invalidateQueries(["docs", "ws1"]);
    unsubscribe();
    assert.equal(notified, 1);
    assert.ok(isStale(getQueryEntry(["docs", "ws1", "p1"]), 60_000));
    assert.ok(isStale(getQueryEntry(["docs", "ws1", "p2"]), 60_000));
    assert.ok(!isStale(getQueryEntry(["docs", "ws2", "p1"]), 60_000));
    assert.equal(getQueryData(["docs", "ws1", "p1"]), 1, "data stays visible while it refreshes");
});

test("clearing the cache drops data and discards responses from the old session", async () => {
    const pending = deferred<string>();
    const request = fetchQuery(["me"], () => pending.promise);
    clearQueryCache();
    pending.resolve("previous user");
    await request;
    assert.equal(getQueryData(["me"]), undefined);
});

test("prefetch skips fresh keys and swallows errors", async () => {
    let calls = 0;
    await fetchQuery(["fresh"], async () => {
        calls += 1;
        return 1;
    });
    prefetchQuery(["fresh"], async () => {
        calls += 1;
        return 2;
    });
    assert.equal(calls, 1);
    prefetchQuery(["broken"], async () => Promise.reject(new Error("nope")));
    await new Promise((r) => setTimeout(r, 0));
    assert.equal((getQueryEntry(["broken"]).error as Error).message, "nope");
});

test("entries are stable snapshots until they change", async () => {
    await fetchQuery(["s"], async () => 1);
    const a = getQueryEntry(["s"]);
    assert.equal(getQueryEntry(["s"]), a);
    setQueryData(["s"], 2);
    assert.notEqual(getQueryEntry(["s"]), a);
});

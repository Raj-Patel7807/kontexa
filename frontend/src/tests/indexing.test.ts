import assert from "node:assert/strict";
import { test } from "node:test";

import {
    applyIndexEvent,
    describeIndex,
    elapsed,
    isIndexActive,
    isProgressEvent,
} from "../lib/indexing.ts";
import type { Repository, WorkspaceEvent } from "../lib/types.ts";

const NOW = Date.parse("2026-12-23T12:00:00Z");
const later = (seconds: number) => new Date(NOW + seconds * 1000).toISOString();

const repo = (patch: Partial<Repository> = {}) =>
    ({ id: "r1", index_status: "ready", index_progress: {}, ...patch }) as Repository;

const event = (type: string, data: Record<string, unknown>) =>
    ({
        id: 1,
        type,
        message: "",
        repository_id: "r1",
        task_id: null,
        data,
        created_at: "",
    }) as WorkspaceEvent;

test("only waiting, running and stopping runs are active", () => {
    assert.deepEqual(
        (["queued", "indexing", "cancelling", "cancelled", "ready", "failed"] as const).filter(
            isIndexActive,
        ),
        ["queued", "indexing", "cancelling"],
    );
});

test("parsing and embedding report the share done from real counts", () => {
    const parsing = describeIndex("indexing", {
        stage: "parsing",
        files_changed: 200,
        files_parsed: 50,
    });
    assert.equal(parsing.fraction, 0.25);
    assert.equal(parsing.detail, "50 of 200 new or changed files");

    const embedding = describeIndex("indexing", {
        stage: "embedding",
        chunks_total: 1610,
        chunks_embedded: 1610,
    });
    assert.equal(embedding.fraction, 1);
    assert.equal(embedding.detail, "1,610 of 1,610 code sections");
});

test("a stage without a known size has no fraction", () => {
    for (const stage of ["fetching", "scanning", "storing", "building_graph"] as const) {
        assert.equal(describeIndex("indexing", { stage }).fraction, null, stage);
    }
    // Nothing to parse is not a 0% bar.
    assert.equal(describeIndex("indexing", { stage: "parsing", files_changed: 0 }).fraction, null);
    assert.equal(describeIndex("queued", {}).fraction, null);
});

test("a rate limit and a scheduled retry are shown while they are in the future", () => {
    const waiting = describeIndex(
        "indexing",
        { stage: "embedding", chunks_total: 10, chunks_embedded: 4, waiting_until: later(20) },
        NOW,
    );
    assert.equal(waiting.title, "Waiting for the AI provider");
    assert.match(waiting.detail!, /continuing in 20 s/);
    assert.equal(waiting.fraction, 0.4);

    const over = describeIndex(
        "indexing",
        { stage: "embedding", chunks_total: 10, waiting_until: later(-5) },
        NOW,
    );
    assert.equal(over.title, "Embedding code for search");

    assert.equal(describeIndex("queued", { retry_at: later(90) }, NOW).title, "Retrying soon");
    assert.equal(describeIndex("queued", { retry_at: later(-1) }, NOW).title, "Waiting to start");
    assert.equal(describeIndex("queued", { force: true }, NOW).title, "Waiting to re-index");
});

test("terminal and stopping states are named", () => {
    assert.equal(describeIndex("cancelling", {}).title, "Stopping");
    assert.equal(describeIndex("cancelled", {}).title, "Stopped");
    assert.equal(describeIndex("failed", {}).title, "Indexing failed");
});

test("elapsed time reads in seconds, minutes and hours", () => {
    assert.equal(elapsed(NOW, NOW + 8_400), "8 s");
    assert.equal(elapsed(NOW, NOW + 252_000), "4 min 12 s");
    assert.equal(elapsed(NOW, NOW + 7_500_000), "2 h 5 min");
    assert.equal(elapsed(later(10), NOW), "0 s");
});

test("progress events patch the cached repository", () => {
    const progress = { stage: "parsing", files_parsed: 3 };
    assert.ok(isProgressEvent(event("repository.progress", { progress })));
    assert.ok(!isProgressEvent(event("repository.indexed", { progress })));

    const patched = applyIndexEvent(
        repo({ index_status: "queued" }),
        event("repository.progress", { progress }),
    );
    assert.equal(patched.index_status, "indexing");
    assert.deepEqual(patched.index_progress, progress);
});

test("progress never overrides a stop that is already known", () => {
    for (const status of ["cancelling", "cancelled"] as const) {
        const cached = repo({ index_status: status });
        assert.equal(
            applyIndexEvent(cached, event("repository.progress", { progress: {} })),
            cached,
        );
    }
    const cached = repo();
    assert.equal(applyIndexEvent(cached, event("repository.progress", {})), cached);
});

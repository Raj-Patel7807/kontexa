"use client";

import Link from "next/link";
import { useState } from "react";

export default function Home() {
  const [activePreview, setActivePreview] = useState<
    "workspace" | "graph" | "tasks"
  >("workspace");

  return (
    <div className="min-h-screen bg-[#09090b] text-zinc-100 antialiased selection:bg-indigo-500/30 selection:text-indigo-200">
      {/* Top Navigation */}
      <header className="sticky top-0 z-50 border-b border-zinc-800/80 bg-[#09090b]/85 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-3.5">
          <Link href="/" className="flex items-center gap-2.5">
            <span className="flex h-7 w-7 items-center justify-center rounded-md bg-indigo-600 font-mono text-xs font-semibold text-white">
              K
            </span>
            <span className="text-sm font-semibold tracking-tight text-white">
              Kontexa
            </span>
          </Link>

          <nav
            aria-label="Primary"
            className="hidden md:flex items-center gap-6 text-xs font-medium text-zinc-400"
          >
            <a href="#capabilities" className="hover:text-zinc-100 transition-colors">
              Capabilities
            </a>
            <a href="#how-it-works" className="hover:text-zinc-100 transition-colors">
              Workflow
            </a>
            <a href="#integrations" className="hover:text-zinc-100 transition-colors">
              Integrations
            </a>
            <a href="#security" className="hover:text-zinc-100 transition-colors">
              Security
            </a>
          </nav>

          <div className="flex items-center gap-2.5">
            <Link
              href="/login"
              className="px-3 py-1.5 text-xs font-medium text-zinc-300 hover:text-white transition-colors"
            >
              Sign in
            </Link>
            <Link
              href="/register"
              className="rounded-md bg-white px-3.5 py-1.5 text-xs font-medium text-zinc-950 hover:bg-zinc-200 transition-colors"
            >
              Get started
            </Link>
          </div>
        </div>
      </header>

      <main>
        {/* Hero */}
        <section className="mx-auto max-w-6xl px-6 pt-20 pb-16">
          <div className="max-w-3xl">
            <div className="inline-flex items-center gap-2 rounded-full border border-zinc-800 bg-zinc-900/70 px-3 py-1 text-[11px] font-medium text-zinc-400 mb-6">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              Engineering Context · Hybrid RAG · Gated Draft PRs
            </div>
            <h1 className="text-4xl sm:text-5xl font-semibold tracking-tight text-white leading-[1.1]">
              One engineering workspace for code, docs, and decisions.
            </h1>
            <p className="mt-5 text-base sm:text-lg text-zinc-400 leading-relaxed max-w-2xl">
              Kontexa connects your GitHub repositories, Linear issues, and internal
              documentation into a grounded workspace. Investigate bugs, plan bounded
              changes, and open human-approved draft pull requests.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link
                href="/register"
                className="rounded-md bg-indigo-600 px-4 py-2.5 text-xs font-medium text-white hover:bg-indigo-500 transition-colors"
              >
                Create workspace
              </Link>
              <Link
                href="/login"
                className="rounded-md border border-zinc-800 bg-zinc-900 px-4 py-2.5 text-xs font-medium text-zinc-200 hover:bg-zinc-800 transition-colors"
              >
                Open console
              </Link>
            </div>
          </div>

          {/* Interactive Product Preview */}
          <div className="mt-14 rounded-xl border border-zinc-800 bg-zinc-950 overflow-hidden">
            <div className="flex items-center justify-between border-b border-zinc-800 bg-zinc-900/60 px-4 py-2.5">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setActivePreview("workspace")}
                  className={`px-2.5 py-1 rounded text-xs font-medium transition-colors ${
                    activePreview === "workspace"
                      ? "bg-zinc-800 text-white"
                      : "text-zinc-400 hover:text-zinc-200"
                  }`}
                >
                  Code Intelligence
                </button>
                <button
                  type="button"
                  onClick={() => setActivePreview("graph")}
                  className={`px-2.5 py-1 rounded text-xs font-medium transition-colors ${
                    activePreview === "graph"
                      ? "bg-zinc-800 text-white"
                      : "text-zinc-400 hover:text-zinc-200"
                  }`}
                >
                  Context Graph
                </button>
                <button
                  type="button"
                  onClick={() => setActivePreview("tasks")}
                  className={`px-2.5 py-1 rounded text-xs font-medium transition-colors ${
                    activePreview === "tasks"
                      ? "bg-zinc-800 text-white"
                      : "text-zinc-400 hover:text-zinc-200"
                  }`}
                >
                  Gated Draft PR
                </button>
              </div>
              <span className="hidden sm:inline font-mono text-[11px] text-zinc-500">
                workspace: core-platform
              </span>
            </div>

            <div className="p-6 font-mono text-xs">
              {activePreview === "workspace" && (
                <div className="space-y-4">
                  <div className="text-zinc-400">
                    <span className="text-indigo-400">query:</span> Where is session
                    CSRF validation enforced?
                  </div>
                  <div className="rounded-lg border border-zinc-800 bg-zinc-900/50 p-4 text-zinc-200 space-y-2">
                    <p>
                      Double-submit HMAC-SHA256 CSRF validation is enforced in{" "}
                      <span className="text-indigo-300">
                        backend/src/kontexa/api/deps.py:225-243
                      </span>{" "}
                      via <span className="text-emerald-400">require_csrf</span>.
                    </p>
                    <p className="text-zinc-400 text-[11px]">
                      Cited commit: a1b2c3d · Verified against indexed AST symbols
                    </p>
                  </div>
                </div>
              )}
              {activePreview === "graph" && (
                <div className="space-y-3">
                  <div className="flex items-center justify-between rounded-lg border border-zinc-800 bg-zinc-900/50 p-3">
                    <span className="text-amber-300">linear:ENG-101</span>
                    <span className="text-zinc-400">
                      &lt;-- RESOLVES (98% confidence) --
                    </span>
                    <span className="text-indigo-300">github:org/core#42</span>
                  </div>
                  <p className="text-zinc-400 text-[11px]">
                    Matched on head branch slug kontexa/task-auth-timing-leak
                  </p>
                </div>
              )}
              {activePreview === "tasks" && (
                <div className="space-y-3">
                  <div className="flex items-center justify-between text-zinc-300">
                    <span>Plan Hash: 8f9c2a...e41b</span>
                    <span className="rounded bg-emerald-950 px-2 py-0.5 text-emerald-400 border border-emerald-800/60">
                      Sandbox Tests Passed
                    </span>
                  </div>
                  <div className="rounded-lg border border-zinc-800 bg-zinc-900/50 p-3 text-zinc-300">
                    - hmac.compare_digest enforced · Draft PR #42 ready for human review · Auto-merge disabled
                  </div>
                </div>
              )}
            </div>
          </div>
        </section>

        {/* Capabilities */}
        <section id="capabilities" className="border-t border-zinc-800/80 py-16">
          <div className="mx-auto max-w-6xl px-6">
            <h2 className="text-xl font-semibold text-white">
              Built for real engineering workflows
            </h2>
            <p className="mt-2 text-sm text-zinc-400 max-w-xl">
              Every module is grounded in your repository, issues, and documentation—never
              generic chat wrappers.
            </p>
            <div className="mt-10 grid grid-cols-1 md:grid-cols-3 gap-6">
              {[
                {
                  title: "Repository Intelligence",
                  body: "AST-aware symbol indexing, hybrid vector + lexical search, and commit-grounded answers with exact file and line citations.",
                },
                {
                  title: "Cross-Tool Context Graph",
                  body: "Connect GitHub pull requests and commits with Linear issues through explainable semantic relationships.",
                },
                {
                  title: "Human-Gated Execution",
                  body: "Plans bind to an immutable SHA-256 plan hash, execute in isolated sandboxes, and open Draft PRs only after explicit approval.",
                },
              ].map((item) => (
                <div
                  key={item.title}
                  className="rounded-lg border border-zinc-800 bg-zinc-900/40 p-5"
                >
                  <h3 className="text-sm font-semibold text-white">{item.title}</h3>
                  <p className="mt-2 text-xs text-zinc-400 leading-relaxed">
                    {item.body}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* How it works */}
        <section id="how-it-works" className="border-t border-zinc-800/80 py-16">
          <div className="mx-auto max-w-6xl px-6">
            <h2 className="text-xl font-semibold text-white">How Kontexa works</h2>
            <div className="mt-8 grid grid-cols-1 md:grid-cols-4 gap-5">
              {[
                { step: "01", title: "Connect", desc: "Link GitHub repositories, Linear issues, and upload internal docs." },
                { step: "02", title: "Index", desc: "Parse AST symbols, chunk documents, and build the context graph." },
                { step: "03", title: "Investigate", desc: "Ask grounded questions or run structured bug & diff workflows." },
                { step: "04", title: "Approve & Ship", desc: "Review diffs and test results, then open a gated Draft PR." },
              ].map((s) => (
                <div key={s.step} className="border-l border-zinc-800 pl-4">
                  <span className="font-mono text-xs text-indigo-400">{s.step}</span>
                  <h3 className="mt-1 text-sm font-semibold text-white">{s.title}</h3>
                  <p className="mt-1 text-xs text-zinc-400 leading-relaxed">{s.desc}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Integrations & Security */}
        <section id="integrations" className="border-t border-zinc-800/80 py-16">
          <div className="mx-auto max-w-6xl px-6 grid grid-cols-1 md:grid-cols-2 gap-10">
            <div>
              <h2 className="text-xl font-semibold text-white">Integrations</h2>
              <p className="mt-2 text-xs text-zinc-400 leading-relaxed">
                OAuth 2.0 &amp; PKCE connections with least-privilege scopes and AES-256-GCM
                encrypted token storage at rest.
              </p>
              <div className="mt-5 flex flex-wrap gap-2">
                {["GitHub Repositories", "GitHub Draft PRs", "Linear Issues", "Markdown & PDF Docs"].map(
                  (tag) => (
                    <span
                      key={tag}
                      className="rounded-md border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-zinc-300"
                    >
                      {tag}
                    </span>
                  )
                )}
              </div>
            </div>

            <div id="security">
              <h2 className="text-xl font-semibold text-white">Security &amp; Privacy</h2>
              <ul className="mt-3 space-y-2 text-xs text-zinc-400">
                <li>• Strict multi-tenant workspace isolation on every query</li>
                <li>• Untrusted data delimiters preventing prompt injection</li>
                <li>• Secret redaction in logs, SSRF guards, and rate limiting</li>
                <li>• Workspace data export and purge governance endpoints</li>
              </ul>
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-zinc-800/80 py-10">
        <div className="mx-auto flex max-w-6xl flex-col sm:flex-row items-center justify-between gap-4 px-6 text-xs text-zinc-500">
          <span>Kontexa · AI Software Engineering Workspace</span>
          <div className="flex items-center gap-5">
            <Link href="/login" className="hover:text-zinc-300">
              Sign in
            </Link>
            <Link href="/register" className="hover:text-zinc-300">
              Register
            </Link>
            <Link href="/dashboard" className="hover:text-zinc-300">
              Dashboard
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}

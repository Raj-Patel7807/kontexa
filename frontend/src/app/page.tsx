"use client";

import Link from "next/link";
import { useState } from "react";
import {
  ArrowRightIcon,
  BookIcon,
  ChatIcon,
  CheckIcon,
  CodeIcon,
  GitHubIcon,
  GraphIcon,
  LayersIcon,
  LockIcon,
  PullRequestIcon,
  ShieldIcon,
  SparklesIcon,
  UsersIcon,
} from "@/components/ui";
import { Logo, LogoMark } from "@/components/brand/logo";
import { ContextGraph3D, GRAPH_LEGEND } from "@/components/landing/context-graph-3d";
import { TiltCard } from "@/components/landing/tilt-card";

type Preview = "docs" | "code" | "pr";

const PREVIEW_TABS: { id: Preview; label: string }[] = [
  { id: "docs", label: "Ask your docs" },
  { id: "code", label: "Code search" },
  { id: "pr", label: "Draft pull request" },
];

const FEATURES = [
  {
    icon: ChatIcon,
    title: "Streaming chat",
    body: "Persistent conversations with live streamed replies, stop, retry, rename and Markdown.",
  },
  {
    icon: BookIcon,
    title: "Answers with sources",
    body: "Upload runbooks, specs and notes. Hybrid vector and keyword retrieval cites the exact passages used.",
  },
  {
    icon: CodeIcon,
    title: "Code intelligence",
    body: "Index GitHub repositories into symbols and chunks, then ask questions answered with file and line citations.",
  },
  {
    icon: GraphIcon,
    title: "Context graph",
    body: "Link GitHub pull requests and commits with Linear issues, and see why each link was made.",
  },
  {
    icon: PullRequestIcon,
    title: "Human-approved changes",
    body: "Agent plans are bound to a hash and need your approval. Patches are syntax-checked and opened only as draft PRs.",
  },
  {
    icon: UsersIcon,
    title: "Workspaces and roles",
    body: "Projects, members and viewer, member, admin and owner roles, enforced by the API on every request.",
  },
];

const STEPS = [
  { title: "Connect", desc: "Sign in, create a workspace and link GitHub or Linear." },
  { title: "Index", desc: "Upload documents and sync repositories in the background." },
  { title: "Ask", desc: "Chat, search code and get answers that cite their sources." },
  { title: "Approve", desc: "Review a plan and its diff before a draft PR is opened." },
];

const SECURITY = [
  { icon: LockIcon, text: "Connector tokens encrypted at rest with AES-256-GCM, never sent to the browser" },
  { icon: LayersIcon, text: "Every query scoped to its workspace, with cross-tenant denial tests" },
  { icon: ShieldIcon, text: "CSRF protection on every session write, rate limiting and secret redaction in logs" },
  { icon: SparklesIcon, text: "Retrieved content is treated as untrusted data, not as instructions" },
];

function PreviewBody({ tab }: { tab: Preview }) {
  if (tab === "docs") {
    return (
      <div className="space-y-4">
        <div className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md border border-white/[0.06] bg-zinc-800/80 px-4 py-2.5 text-sm text-zinc-100">
          How do we roll back a bad release?
        </div>
        <div className="flex gap-3">
          <LogoMark size={28} className="mt-0.5 shrink-0" />
          <div className="min-w-0 space-y-3 text-sm leading-relaxed text-zinc-300">
            <p>
              Redeploy the previous image tag from the deploy dashboard, then confirm{" "}
              <code className="rounded bg-white/[0.06] px-1 py-0.5 font-mono text-[13px] text-indigo-200">/ready</code>{" "}
              returns 200 before announcing the rollback <span className="text-indigo-300">[1]</span>.
            </p>
            <div className="flex flex-wrap gap-2">
              <span className="inline-flex items-center gap-2 rounded-lg border border-white/[0.08] bg-white/[0.03] px-2.5 py-1.5 text-xs text-zinc-300">
                <span className="flex h-4 w-4 items-center justify-center rounded bg-indigo-500/15 text-[10px] text-indigo-300">1</span>
                deploy-runbook.md · chunk 3
              </span>
            </div>
          </div>
        </div>
      </div>
    );
  }
  if (tab === "code") {
    return (
      <div className="space-y-3 font-mono text-[13px]">
        <div className="flex items-center gap-2 rounded-lg border border-white/[0.08] bg-black/30 px-3 py-2 text-zinc-300">
          <span className="text-indigo-300">›</span> where is CSRF validated?
        </div>
        {[
          { file: "api/deps.py", line: "225", sym: "require_csrf" },
          { file: "core/security.py", line: "88", sym: "verify_csrf_token" },
        ].map((r) => (
          <div key={r.file} className="rounded-lg border border-white/[0.07] bg-white/[0.02] p-3">
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="text-zinc-200">
                {r.file}
                <span className="text-zinc-500">:{r.line}</span>
              </span>
              <span className="rounded-full border border-emerald-500/20 bg-emerald-500/10 px-2 py-0.5 text-[11px] text-emerald-300">
                function
              </span>
            </div>
            <p className="mt-1.5 text-zinc-400">
              def <span className="text-indigo-300">{r.sym}</span>(request) -&gt; None:
            </p>
          </div>
        ))}
      </div>
    );
  }
  return (
    <div className="space-y-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-mono text-xs text-zinc-400">plan 8f9c2a…e41b</span>
        <span className="rounded-full border border-amber-500/25 bg-amber-500/10 px-2.5 py-0.5 text-xs text-amber-300">
          Waiting for your approval
        </span>
      </div>
      <div className="overflow-hidden rounded-lg border border-white/[0.07] font-mono text-[12.5px]">
        <div className="border-b border-white/[0.06] bg-white/[0.03] px-3 py-1.5 text-xs text-zinc-400">auth/session.py</div>
        <div className="bg-rose-500/[0.08] px-3 py-1 text-rose-200">- if token == expected:</div>
        <div className="bg-emerald-500/[0.08] px-3 py-1 text-emerald-200">+ if hmac.compare_digest(token, expected):</div>
      </div>
      <ul className="space-y-1.5 text-xs text-zinc-400">
        <li className="flex items-center gap-2">
          <CheckIcon className="h-3.5 w-3.5 text-emerald-400" /> Patch passes a syntax check
        </li>
        <li className="flex items-center gap-2">
          <CheckIcon className="h-3.5 w-3.5 text-emerald-400" /> Opens as a draft pull request; merging stays with you
        </li>
      </ul>
    </div>
  );
}

const REPO_URL = "https://github.com/Raj-Patel7807/kontexa";

const FOOTER_COLUMNS: { title: string; links: { label: string; href: string; external?: boolean }[] }[] = [
  {
    title: "Product",
    links: [
      { label: "Features", href: "#features" },
      { label: "How it works", href: "#how-it-works" },
      { label: "Security", href: "#security" },
    ],
  },
  {
    title: "Account",
    links: [
      { label: "Sign in", href: "/login" },
      { label: "Create account", href: "/register" },
    ],
  },
  {
    title: "Open source",
    links: [
      { label: "GitHub", href: REPO_URL, external: true },
      { label: "Documentation", href: `${REPO_URL}#readme`, external: true },
      { label: "Security policy", href: `${REPO_URL}/blob/main/SECURITY.md`, external: true },
    ],
  },
];

export default function Home() {
  const [tab, setTab] = useState<Preview>("docs");

  return (
    <div className="min-h-screen overflow-x-hidden bg-canvas text-zinc-100">
      <header className="sticky top-0 z-50 border-b border-white/[0.06] bg-canvas/70 backdrop-blur-xl">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-3">
          <Link href="/" className="flex items-center" aria-label="Kontexa home">
            <Logo />
          </Link>
          <nav aria-label="Primary" className="hidden items-center gap-7 text-sm text-zinc-400 md:flex">
            <a href="#features" className="transition-colors hover:text-white">
              Features
            </a>
            <a href="#how-it-works" className="transition-colors hover:text-white">
              How it works
            </a>
            <a href="#security" className="transition-colors hover:text-white">
              Security
            </a>
          </nav>
          <div className="flex items-center gap-2">
            <Link href="/login" className="rounded-lg px-3 py-1.5 text-sm text-zinc-300 transition-colors hover:text-white">
              Sign in
            </Link>
            <Link
              href="/register"
              className="rounded-lg bg-white px-3.5 py-1.5 text-sm font-medium text-zinc-950 transition-colors hover:bg-zinc-200"
            >
              Get started
            </Link>
          </div>
        </div>
      </header>

      <main>
        <section className="relative">
          <div aria-hidden="true" className="pointer-events-none absolute inset-0 bg-grid [mask-image:radial-gradient(ellipse_at_top,black_30%,transparent_70%)]" />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute left-1/2 top-[-12rem] h-[36rem] w-[60rem] -translate-x-1/2 rounded-full bg-[radial-gradient(closest-side,rgb(99_102_241/0.28),transparent)]"
          />
          <div className="relative mx-auto max-w-6xl px-6 pb-20 pt-20 text-center md:pt-28">
            <div className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.03] px-3 py-1 text-xs text-zinc-300 animate-fade-in">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              Grounded answers that cite their sources
            </div>
            <h1 className="mx-auto mt-6 max-w-4xl text-4xl font-semibold leading-[1.05] tracking-tight sm:text-6xl animate-slide-up">
              <span className="text-gradient">One workspace for your</span>{" "}
              <span className="text-gradient-accent">code, docs and decisions</span>
            </h1>
            <p className="mx-auto mt-6 max-w-2xl text-base leading-relaxed text-zinc-400 sm:text-lg animate-slide-up [animation-delay:80ms]">
              Kontexa brings your GitHub repositories, Linear issues and internal documents into one place.
              Ask questions, investigate bugs and plan changes that you approve before anything is opened.
            </p>
            <div className="mt-9 flex flex-wrap items-center justify-center gap-3 animate-slide-up [animation-delay:160ms]">
              <Link
                href="/register"
                className="group inline-flex h-11 items-center gap-2 rounded-xl bg-gradient-to-b from-indigo-500 to-indigo-600 px-5 text-sm font-medium text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.18)] transition-shadow hover:shadow-glow"
              >
                Create a workspace
                <ArrowRightIcon className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
              </Link>
              <Link
                href="/login"
                className="inline-flex h-11 items-center rounded-xl border border-white/10 bg-white/[0.03] px-5 text-sm font-medium text-zinc-200 transition-colors hover:border-white/20 hover:bg-white/[0.06]"
              >
                Sign in
              </Link>
            </div>

            <TiltCard max={3} className="mx-auto mt-16 max-w-4xl rounded-2xl text-left animate-scale-in [animation-delay:240ms]">
              <div aria-hidden="true" className="absolute -inset-px rounded-2xl bg-gradient-to-b from-white/15 to-transparent" />
              <div className="relative overflow-hidden rounded-2xl border border-white/[0.08] bg-zinc-950/90 shadow-pop backdrop-blur">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.06] bg-white/[0.02] px-4 py-2.5">
                  <div className="flex items-center gap-1.5" aria-hidden="true">
                    <span className="h-2.5 w-2.5 rounded-full bg-zinc-700" />
                    <span className="h-2.5 w-2.5 rounded-full bg-zinc-700" />
                    <span className="h-2.5 w-2.5 rounded-full bg-zinc-700" />
                  </div>
                  <div role="tablist" aria-label="Product preview" className="flex gap-1 rounded-lg bg-black/30 p-0.5">
                    {PREVIEW_TABS.map((t) => (
                      <button
                        key={t.id}
                        type="button"
                        role="tab"
                        aria-selected={tab === t.id}
                        onClick={() => setTab(t.id)}
                        className={`rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                          tab === t.id ? "bg-white/[0.09] text-white" : "text-zinc-400 hover:text-zinc-200"
                        }`}
                      >
                        {t.label}
                      </button>
                    ))}
                  </div>
                  <span className="hidden text-[11px] text-zinc-500 sm:inline">Example</span>
                </div>
                <div key={tab} role="tabpanel" className="min-h-[15rem] p-6 animate-fade-in">
                  <PreviewBody tab={tab} />
                </div>
              </div>
            </TiltCard>
          </div>
        </section>

        <section aria-label="Integrations" className="border-y border-white/[0.06] bg-white/[0.01]">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-center gap-x-10 gap-y-4 px-6 py-7 text-sm text-zinc-400">
            <span className="text-xs uppercase tracking-wider text-zinc-500">Works with</span>
            <span className="flex items-center gap-2">
              <GitHubIcon className="h-4 w-4" /> GitHub
            </span>
            <span className="flex items-center gap-2">
              <LayersIcon className="h-4 w-4" /> Linear
            </span>
            <span className="flex items-center gap-2">
              <BookIcon className="h-4 w-4" /> Markdown, PDF and text
            </span>
            <span className="flex items-center gap-2">
              <CodeIcon className="h-4 w-4" /> Python, JavaScript and TypeScript
            </span>
          </div>
        </section>

        <section id="features" className="mx-auto max-w-6xl scroll-mt-20 px-6 py-24">
          <div className="max-w-2xl">
            <p className="text-sm font-medium text-indigo-300">Features</p>
            <h2 className="mt-2 text-3xl font-semibold tracking-tight text-gradient sm:text-4xl">
              Built around your engineering context
            </h2>
            <p className="mt-3 text-zinc-400">
              Answers come from your repositories, issues and documents, with the sources shown so you can check them.
            </p>
          </div>
          <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map(({ icon: Icon, title, body }) => (
              <TiltCard
                key={title}
                className="group overflow-hidden rounded-2xl border border-white/[0.07] bg-surface/60 p-6 hover:border-white/15"
              >
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute -right-16 -top-16 h-40 w-40 rounded-full bg-indigo-500/10 opacity-0 blur-2xl transition-opacity duration-300 group-hover:opacity-100"
                />
                <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-indigo-500/20 bg-indigo-500/10 text-indigo-300">
                  <Icon className="h-5 w-5" />
                </span>
                <h3 className="mt-5 font-semibold text-white">{title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-zinc-400">{body}</p>
              </TiltCard>
            ))}
          </div>
        </section>

        <section aria-labelledby="graph-heading" className="border-t border-white/[0.06]">
          <div className="mx-auto grid max-w-6xl items-center gap-10 px-6 py-24 md:grid-cols-[1fr_1.15fr]">
            <div>
              <p className="text-sm font-medium text-indigo-300">Context graph</p>
              <h2 id="graph-heading" className="mt-2 text-3xl font-semibold tracking-tight text-gradient sm:text-4xl">
                See how your work connects
              </h2>
              <p className="mt-3 text-zinc-400">
                Kontexa links Linear issues to the GitHub pull requests that implement or resolve them, so you can
                follow a ticket to the change and the repository it landed in.
              </p>
              <ul className="mt-6 flex flex-wrap gap-4 text-sm text-zinc-300">
                {GRAPH_LEGEND.map((item) => (
                  <li key={item.label} className="flex items-center gap-2">
                    <span className="h-2 w-2 rounded-full" style={{ background: `rgb(${item.rgb})` }} />
                    {item.label}
                  </li>
                ))}
              </ul>
              <p className="mt-6 text-xs text-zinc-500">Example graph. Drag to turn it, point at a node to see its name.</p>
            </div>
            <div className="relative">
              <div
                aria-hidden="true"
                className="pointer-events-none absolute inset-8 rounded-full bg-[radial-gradient(closest-side,rgb(99_102_241/0.18),transparent)]"
              />
              <ContextGraph3D className="aspect-square w-full max-w-[32rem] md:ml-auto" />
            </div>
          </div>
        </section>

        <section id="how-it-works" className="scroll-mt-20 border-t border-white/[0.06]">
          <div className="mx-auto max-w-6xl px-6 py-24">
            <div className="max-w-2xl">
              <p className="text-sm font-medium text-indigo-300">How it works</p>
              <h2 className="mt-2 text-3xl font-semibold tracking-tight text-gradient sm:text-4xl">From connection to reviewed change</h2>
            </div>
            <ol className="mt-12 grid gap-4 md:grid-cols-4">
              {STEPS.map((s, i) => (
                <li key={s.title} className="relative rounded-2xl border border-white/[0.07] bg-surface/40 p-5">
                  <span className="font-mono text-xs text-indigo-300">0{i + 1}</span>
                  <h3 className="mt-2 font-semibold text-white">{s.title}</h3>
                  <p className="mt-1.5 text-sm leading-relaxed text-zinc-400">{s.desc}</p>
                  {i < STEPS.length - 1 && (
                    <ArrowRightIcon
                      className="absolute -right-3.5 top-1/2 z-10 hidden h-4 w-4 -translate-y-1/2 text-zinc-600 md:block"
                    />
                  )}
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section id="security" className="scroll-mt-20 border-t border-white/[0.06]">
          <div className="mx-auto grid max-w-6xl gap-12 px-6 py-24 md:grid-cols-[1fr_1.2fr] md:items-center">
            <div>
              <p className="text-sm font-medium text-indigo-300">Security</p>
              <h2 className="mt-2 text-3xl font-semibold tracking-tight text-gradient sm:text-4xl">Your context stays yours</h2>
              <p className="mt-3 text-zinc-400">
                Authorization happens on the server for every request. Admins can export a workspace, and owners can delete it.
              </p>
            </div>
            <ul className="grid gap-3">
              {SECURITY.map(({ icon: Icon, text }) => (
                <li key={text} className="flex items-start gap-3 rounded-xl border border-white/[0.07] bg-surface/50 p-4">
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white/[0.05] text-zinc-200">
                    <Icon className="h-4 w-4" />
                  </span>
                  <span className="pt-1 text-sm text-zinc-300">{text}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="px-6 pb-24">
          <div className="relative mx-auto max-w-5xl overflow-hidden rounded-3xl border border-white/[0.08] bg-gradient-to-b from-indigo-500/[0.12] to-transparent px-6 py-16 text-center">
            <div aria-hidden="true" className="pointer-events-none absolute inset-0 bg-grid [mask-image:radial-gradient(ellipse_at_center,black_20%,transparent_70%)]" />
            <h2 className="relative text-3xl font-semibold tracking-tight text-gradient sm:text-4xl">Bring your team&apos;s context together</h2>
            <p className="relative mx-auto mt-3 max-w-xl text-zinc-400">Create a workspace, add a document and ask your first question in a few minutes.</p>
            <Link
              href="/register"
              className="group relative mt-8 inline-flex h-11 items-center gap-2 rounded-xl bg-white px-5 text-sm font-medium text-zinc-950 transition-colors hover:bg-zinc-200"
            >
              Get started
              <ArrowRightIcon className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
            </Link>
          </div>
        </section>
      </main>

      <footer className="border-t border-white/[0.06]">
        <div className="mx-auto grid max-w-6xl gap-10 px-6 py-12 sm:grid-cols-2 lg:grid-cols-[1.4fr_1fr_1fr_1fr]">
          <div className="space-y-3">
            <Logo />
            <p className="max-w-xs text-sm leading-relaxed text-zinc-500">
              Answers from your code and docs, with sources. Changes only after you approve them.
            </p>
          </div>
          {FOOTER_COLUMNS.map((column) => (
            <nav key={column.title} aria-label={column.title} className="space-y-3 text-sm">
              <h2 className="text-xs font-medium uppercase tracking-wider text-zinc-400">{column.title}</h2>
              <ul className="space-y-2">
                {column.links.map((link) => (
                  <li key={link.label}>
                    {link.external ? (
                      <a
                        href={link.href}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-zinc-500 transition-colors hover:text-zinc-200"
                      >
                        {link.label}
                      </a>
                    ) : (
                      <Link href={link.href} className="text-zinc-500 transition-colors hover:text-zinc-200">
                        {link.label}
                      </Link>
                    )}
                  </li>
                ))}
              </ul>
            </nav>
          ))}
        </div>
        <div className="border-t border-white/[0.04]">
          <p className="mx-auto max-w-6xl px-6 py-5 text-xs text-zinc-600">
            © 2026 Kontexa · Open source under the Apache License 2.0
          </p>
        </div>
      </footer>
    </div>
  );
}

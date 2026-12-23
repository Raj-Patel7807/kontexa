/** Shapes returned by the API. Keep in step with backend/src/kontexa/schemas and api. */

export type Role = "viewer" | "member" | "admin" | "owner";

export interface Workspace {
    workspace_id: string;
    name: string;
    slug: string;
    role: Role;
}

export interface CurrentUser {
    id: string;
    email: string;
    name: string;
    avatar_url?: string | null;
    workspaces: Workspace[];
}

export interface Member {
    user_id: string;
    email: string;
    name: string | null;
    role: Role;
}

export interface RepositorySettings {
    install_command: string | null;
    test_command: string | null;
    auto_review: boolean;
}

export type IndexState = "queued" | "indexing" | "cancelling" | "cancelled" | "ready" | "failed";
export type IndexStage =
    | "fetching"
    | "scanning"
    | "parsing"
    | "storing"
    | "building_graph"
    | "embedding";

/** What the current or last index run has done. A count is absent until it is known. */
export interface IndexProgress {
    stage?: IndexStage | null;
    queued_at?: string | null;
    started_at?: string | null;
    stage_started_at?: string | null;
    updated_at?: string | null;
    finished_at?: string | null;
    force?: boolean;
    attempt?: number | null;
    commit?: string | null;
    files_total?: number | null;
    files_changed?: number | null;
    files_parsed?: number | null;
    files_removed?: number | null;
    files_skipped?: number | null;
    chunks_total?: number | null;
    chunks_embedded?: number | null;
    embeddings_reused?: number | null;
    waiting_until?: string | null;
    retry_at?: string | null;
    last_error?: string | null;
    cancel_requested_at?: string | null;
}

export interface Repository {
    id: string;
    full_name: string;
    description: string | null;
    private: boolean;
    default_branch: string;
    branch: string;
    language: string | null;
    index_status: IndexState;
    index_progress: IndexProgress;
    index_error: string | null;
    index_warning: string | null;
    indexed_commit: string | null;
    indexed_at: string | null;
    file_count: number;
    symbol_count: number;
    chunk_count: number;
    settings: RepositorySettings;
    created_at: string;
}

export interface AvailableRepository {
    full_name: string;
    description: string | null;
    private: boolean;
    language: string | null;
    default_branch: string;
    pushed_at: string | null;
    connected: boolean;
}

export interface FileEntry {
    path: string;
    language: string;
    line_count: number;
    size_bytes: number;
}

export interface CodeSymbol {
    id: string;
    parent_id: string | null;
    name: string;
    qualified_name: string;
    kind: string;
    signature: string;
    docstring: string | null;
    start_line: number;
    end_line: number;
    importance: number;
}

export interface SymbolHit extends CodeSymbol {
    path: string;
}

export interface Relation {
    symbol_id: string | null;
    name: string;
    path: string;
    line: number;
    kind: string;
    confidence: number;
}

export interface SymbolDetail extends SymbolHit {
    callers: Relation[];
    callees: Relation[];
}

export interface SourceFile extends FileEntry {
    content: string;
    symbols: CodeSymbol[];
    imports: string[];
    imported_by: string[];
    packages: string[];
}

export interface SearchHit {
    path: string;
    language: string;
    start_line: number;
    end_line: number;
    symbol: string | null;
    content: string;
    score: number;
    reasons: string[];
}

export interface SearchResponse {
    results: SearchHit[];
    degraded: boolean;
}

export interface Commit {
    sha: string;
    message: string;
    author: string | null;
    date: string | null;
}

export interface PullRequest {
    number: number;
    title: string;
    author: string | null;
    draft: boolean;
    branch: string;
    url: string;
    updated_at: string;
}

export interface Issue {
    number: number;
    title: string;
    body: string | null;
    author: string | null;
    labels: string[];
    url: string;
    updated_at: string;
}

export interface Memory {
    id: string;
    kind: "rule" | "decision" | "note";
    content: string;
    created_at: string;
}

export interface Citation {
    path: string;
    start_line: number;
    end_line: number;
    symbol?: string | null;
    language: string;
}

export interface AgentStep {
    tool: string;
    target: string;
    reason: string;
}

export type ChatMode = "ask" | "agent";

export interface Conversation {
    id: string;
    title: string;
    updated_at: string;
}

export interface ChatMessage {
    id: string;
    role: "user" | "assistant";
    content: string;
    mode: ChatMode;
    citations: Citation[];
    steps: AgentStep[];
    error: string | null;
}

export type AnalysisKind = "explain" | "bugs" | "tests" | "review";
export type Severity = "critical" | "high" | "medium" | "low";

export interface AnalysisTarget {
    path?: string;
    symbol_id?: string;
    symbol?: string;
    pull?: number;
    commit?: string;
    diff?: string;
}

export interface Investigation {
    status: "running" | "done" | "failed";
    error?: string;
    verdict?: "confirmed" | "refuted" | "inconclusive";
    summary?: string;
    root_cause?: string;
    evidence?: string[];
    fix?: string | null;
    steps?: AgentStep[];
}

export interface Finding {
    id: string;
    run_id: string;
    path: string;
    start_line: number;
    end_line: number;
    severity: Severity;
    category: string;
    title: string;
    description: string;
    suggestion: string | null;
    source: "static" | "model" | "both";
    confidence: number;
    status: "open" | "resolved" | "dismissed";
    investigation: Investigation | null;
}

export interface AnalysisRun {
    id: string;
    kind: AnalysisKind;
    status: "queued" | "running" | "done" | "failed";
    target: AnalysisTarget;
    commit_sha: string | null;
    error: string | null;
    created_at: string;
    finished_at: string | null;
}

export interface AnalysisSummary extends AnalysisRun {
    finding_count: number;
}

export interface AnalysisDetail<Result = Record<string, unknown>> extends AnalysisRun {
    result: Result | null;
    findings: Finding[];
}

export interface ExplainResult {
    summary: string;
    responsibilities: string[];
    flow: string[];
    key_parts: { name: string; start_line: number; end_line: number; explanation: string }[];
    dependencies: string[];
    used_by: string[];
    caveats: string[];
    language: string;
    lines: [number, number];
}

export interface BugsResult {
    lines_checked: number;
    discarded: number;
}

export interface TestsResult {
    framework: string;
    language: string;
    test_path: string;
    code: string;
    cases: { name: string; covers: string }[];
    notes: string[];
    syntax_error: string | null;
}

export interface ReviewResult {
    title: string;
    summary: string;
    risk: "low" | "medium" | "high";
    strengths: string[];
    missing_tests: string[];
    files: { path: string; additions: number; deletions: number }[];
    omitted_files: string[];
    discarded: number;
    diff: string | null;
    published_url?: string;
}

export type TaskStatus =
    | "planning"
    | "plan_review"
    | "executing"
    | "ready"
    | "publishing"
    | "completed"
    | "failed"
    | "cancelled";

export interface Task {
    id: string;
    repository_id: string;
    repository: string;
    title: string;
    description: string;
    source: "prompt" | "issue" | "finding";
    issue_number: number | null;
    status: TaskStatus;
    error: string | null;
    branch_name: string | null;
    pr_number: number | null;
    pr_url: string | null;
    created_at: string;
    updated_at: string;
}

export interface PlanContent {
    summary: string;
    approach: string;
    steps: {
        title: string;
        description: string;
        files: { path: string; action: "modify" | "create" | "delete"; reason: string }[];
    }[];
    acceptance_criteria: string[];
    test_strategy: string;
    risks: string[];
    assumptions: string[];
}

export interface TaskPlan {
    id: string;
    version: number;
    plan_hash: string;
    base_commit: string;
    content: PlanContent;
    feedback: string | null;
    created_at: string;
}

export interface TestRun {
    phase: string;
    command: string;
    status: "passed" | "failed" | "timeout" | "error" | "not_run";
    exit_code: number | null;
    duration_ms: number;
    output: string;
}

export interface Verification {
    scope: boolean;
    secrets: boolean;
    syntax: boolean;
    tests: TestRun["status"];
    criteria: { criterion: string; met: boolean; explanation: string }[];
    concerns: string[];
}

export interface TaskExecution {
    id: string;
    number: number;
    status: "running" | "succeeded" | "failed" | "cancelled";
    patch: string | null;
    patch_hash: string | null;
    files: { path: string; action: string; additions: number; deletions: number }[];
    test_runs: TestRun[];
    repair_attempts: number;
    verification: Verification | null;
    error: string | null;
}

export interface TaskDetail extends Task {
    plan: TaskPlan | null;
    execution: TaskExecution | null;
    approvals: {
        action: "plan" | "publish";
        decision: "approved" | "rejected";
        user: string | null;
        comment: string | null;
        created_at: string;
    }[];
    timeline: { id: number; type: string; message: string; created_at: string }[];
}

export interface WorkspaceEvent {
    id: number;
    type: string;
    message: string;
    repository_id: string | null;
    task_id: string | null;
    data: Record<string, unknown>;
    created_at: string;
}

export interface Overview {
    repositories: number;
    symbols: number;
    open_findings: Partial<Record<Severity, number>>;
    tasks: Partial<Record<TaskStatus, number>>;
    analyses_30d: number;
    recent: WorkspaceEvent[];
}

export interface UsageRow {
    purpose: string;
    model: string;
    requests: number;
    prompt_tokens: number;
    completion_tokens: number;
    cost_usd: number;
}

export interface GitHubConnection {
    configured: boolean;
    connected: boolean;
    account: string | null;
    scopes: string[];
    connected_at: string | null;
}

export interface WorkerHealth {
    status: "ok" | "delayed" | "no_workers";
    workers: number;
    queued: number;
    running: number;
    oldest_wait_seconds: number;
}

export interface AIStatus {
    provider: string;
    chat_model: string;
    embedding_model: string;
    demo: boolean;
    sandbox: boolean;
}

# Frontend UX, Accessibility & Performance Standards

---

## 1. Accessibility & Keyboard Navigation

- **Skip-to-Content**: `AppShell` provides a keyboard-focusable `Skip to main content` link targeting `#main-content`.
- **Landmarks & ARIA**:
    - Primary navigation uses `<nav>` with clear active link styling.
    - Mobile menu toggle exposes `aria-label="Toggle navigation"` and `aria-expanded`.
    - All form inputs have explicit `<label>` elements and `required` attributes where applicable.
- **Responsive Design**:
    - Mobile-first collapsible sidebar (`md:flex` on desktop, toggleable drawer on mobile).

---

## 2. State Handling & Performance Budgets

- **Loading / Empty / Error / Success States**: Every page (`dashboard`, `chat`, `code`, `workflows`, `tools`, `tasks`, `pull-requests`, `context-graph`, `repositories`, `settings`) renders explicit skeleton loaders, empty-state guidance, and error banners.
- **No Fake Data**: All metrics, citations, diffs, and sync statuses are backed by live API responses.
- **List Budgets**: Context graph queries and workspace lists enforce server-side `limit` bounds (`10–50` items) to prevent unbounded DOM rendering.
- **Privacy-Conscious Analytics**: No third-party tracking scripts or prompt/code telemetry are collected by default.

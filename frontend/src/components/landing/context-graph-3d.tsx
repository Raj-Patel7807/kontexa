"use client";

import * as React from "react";

type Kind = "hub" | "repo" | "pr" | "issue";

interface GraphNode {
  label: string;
  kind: Kind;
  x: number;
  y: number;
  z: number;
}

const COLORS: Record<Kind, string> = {
  hub: "165 180 252",
  repo: "129 140 248",
  pr: "52 211 153",
  issue: "251 191 36",
};

export const GRAPH_LEGEND: { label: string; rgb: string }[] = [
  { label: "Repositories", rgb: COLORS.repo },
  { label: "Pull requests", rgb: COLORS.pr },
  { label: "Issues", rgb: COLORS.issue },
];

// Example sources only: the real graph is built from a workspace's own content.
const SOURCES: [string, Exclude<Kind, "hub">][] = [
  ["acme/api", "repo"],
  ["acme/web", "repo"],
  ["acme/workers", "repo"],
  ["acme/infra", "repo"],
  ["acme/docs", "repo"],
  ["#412 Refresh expired sessions", "pr"],
  ["#418 Cache search results", "pr"],
  ["#421 Retry OAuth exchange", "pr"],
  ["#427 Workspace export", "pr"],
  ["#433 Rate limit alerts", "pr"],
  ["#438 PDF ingestion", "pr"],
  ["#441 Faster cold start", "pr"],
  ["ENG-142 Session expiry", "issue"],
  ["ENG-157 Slow search", "issue"],
  ["ENG-163 OAuth retries", "issue"],
  ["ENG-171 Export workspace", "issue"],
  ["ENG-180 Rate limit alerts", "issue"],
  ["ENG-188 Ingest PDFs", "issue"],
  ["ENG-194 Cold start time", "issue"],
  ["ENG-199 Flaky deploys", "issue"],
]

function buildGraph(): { nodes: GraphNode[]; edges: [number, number][] } {
  const nodes: GraphNode[] = [{ label: "Your workspace", kind: "hub", x: 0, y: 0, z: 0 }];
  const n = SOURCES.length;
  const golden = Math.PI * (3 - Math.sqrt(5));
  SOURCES.forEach(([label, kind], i) => {
    // Points spread evenly over a sphere, with a deterministic wobble in radius.
    const y = 1 - (i / (n - 1)) * 2;
    const r = Math.sqrt(1 - y * y);
    const theta = golden * i;
    const radius = 0.82 + 0.18 * Math.sin(i * 12.9898);
    nodes.push({ label, kind, x: Math.cos(theta) * r * radius, y: y * radius, z: Math.sin(theta) * r * radius });
  });

  const edges: [number, number][] = [];
  const seen = new Set<string>();
  const add = (a: number, b: number) => {
    const key = a < b ? `${a}-${b}` : `${b}-${a}`;
    if (a !== b && !seen.has(key)) {
      seen.add(key);
      edges.push([a, b]);
    }
  };
  for (let i = 1; i < nodes.length; i++) {
    const near = nodes
      .map((m, j) => ({ j, d: j === 0 ? Infinity : (m.x - nodes[i].x) ** 2 + (m.y - nodes[i].y) ** 2 + (m.z - nodes[i].z) ** 2 }))
      .sort((a, b) => a.d - b.d);
    add(i, near[1].j);
    add(i, near[2].j);
    if (i % 3 === 0) add(0, i);
  }
  return { nodes, edges };
}

/**
 * A small context graph drawn in 3D on a canvas. It turns slowly, can be dragged, and
 * names the node under the pointer. It stops drawing while off screen.
 */
export function ContextGraph3D({ className = "" }: { className?: string }) {
  const canvasRef = React.useRef<HTMLCanvasElement>(null);
  const [hovered, setHovered] = React.useState<{ label: string; kind: Kind } | null>(null);

  React.useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    const { nodes, edges } = buildGraph();
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let width = 0;
    let height = 0;
    let rotY = 0.6;
    let rotX = -0.25;
    let velY = reduced ? 0 : 0.0022;
    let velX = 0;
    let dragging: { x: number; y: number } | null = null;
    let pointer: { x: number; y: number } | null = null;
    let hoverIndex = -1;
    let visible = true;
    let raf = 0;
    let projected: { sx: number; sy: number; scale: number; depth: number }[] = [];

    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = rect.width;
      height = rect.height;
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const project = () => {
      const cy = Math.cos(rotY);
      const sy = Math.sin(rotY);
      const cx = Math.cos(rotX);
      const sx = Math.sin(rotX);
      const size = Math.min(width, height) * 0.4;
      projected = nodes.map((p) => {
        const x1 = p.x * cy - p.z * sy;
        const z1 = p.x * sy + p.z * cy;
        const y1 = p.y * cx - z1 * sx;
        const z2 = p.y * sx + z1 * cx;
        const scale = 2.6 / (2.6 + z2);
        return { sx: width / 2 + x1 * size * scale, sy: height / 2 + y1 * size * scale, scale, depth: z2 };
      });
    };

    const draw = () => {
      project();
      ctx.clearRect(0, 0, width, height);

      if (pointer && !dragging) {
        let best = -1;
        let bestD = 18 * 18;
        projected.forEach((p, i) => {
          const d = (p.sx - pointer!.x) ** 2 + (p.sy - pointer!.y) ** 2;
          if (d < bestD) {
            bestD = d;
            best = i;
          }
        });
        if (best !== hoverIndex) {
          hoverIndex = best;
          setHovered(best >= 0 ? { label: nodes[best].label, kind: nodes[best].kind } : null);
          canvas.style.cursor = best >= 0 ? "pointer" : "grab";
        }
      }

      ctx.lineWidth = 1;
      for (const [a, b] of edges) {
        const pa = projected[a];
        const pb = projected[b];
        const lit = hoverIndex === a || hoverIndex === b;
        const depth = (pa.depth + pb.depth) / 2;
        const alpha = lit ? 0.7 : 0.08 + (1 - (depth + 1) / 2) * 0.22;
        ctx.strokeStyle = lit ? `rgb(${COLORS[nodes[a === hoverIndex ? b : a].kind]} / ${alpha})` : `rgb(148 163 184 / ${alpha})`;
        ctx.beginPath();
        ctx.moveTo(pa.sx, pa.sy);
        ctx.lineTo(pb.sx, pb.sy);
        ctx.stroke();
      }

      const order = projected.map((_, i) => i).sort((a, b) => projected[b].depth - projected[a].depth);
      for (const i of order) {
        const p = projected[i];
        const node = nodes[i];
        const near = 1 - (p.depth + 1) / 2;
        const r = (node.kind === "hub" ? 7 : 3.6) * p.scale * (i === hoverIndex ? 1.5 : 1);
        const rgb = COLORS[node.kind];
        const glow = ctx.createRadialGradient(p.sx, p.sy, 0, p.sx, p.sy, r * 4);
        glow.addColorStop(0, `rgb(${rgb} / ${0.25 + near * 0.25})`);
        glow.addColorStop(1, `rgb(${rgb} / 0)`);
        ctx.fillStyle = glow;
        ctx.beginPath();
        ctx.arc(p.sx, p.sy, r * 4, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = `rgb(${rgb} / ${0.45 + near * 0.55})`;
        ctx.beginPath();
        ctx.arc(p.sx, p.sy, r, 0, Math.PI * 2);
        ctx.fill();
      }
    };

    const tick = () => {
      if (!dragging) {
        rotY += velY;
        rotX += velX;
        rotX = Math.max(-1, Math.min(1, rotX));
        // After a drag, ease back to the slow idle spin.
        const idle = reduced ? 0 : 0.0022;
        velY += (idle - velY) * 0.02;
        velX *= 0.94;
      }
      draw();
      raf = visible && (!reduced || dragging || Math.abs(velY) > 0.0001) ? requestAnimationFrame(tick) : 0;
    };
    const start = () => {
      if (!raf) raf = requestAnimationFrame(tick);
    };

    const local = (e: PointerEvent) => {
      const rect = canvas.getBoundingClientRect();
      return { x: e.clientX - rect.left, y: e.clientY - rect.top };
    };
    const onDown = (e: PointerEvent) => {
      dragging = local(e);
      canvas.setPointerCapture(e.pointerId);
      canvas.style.cursor = "grabbing";
      start();
    };
    const onMove = (e: PointerEvent) => {
      const at = local(e);
      pointer = at;
      if (dragging) {
        const dx = at.x - dragging.x;
        const dy = at.y - dragging.y;
        velY = dx * 0.006;
        velX = dy * 0.006;
        rotY += velY;
        rotX = Math.max(-1, Math.min(1, rotX + velX));
        dragging = at;
      }
      if (!raf) draw();
    };
    const onUp = (e: PointerEvent) => {
      dragging = null;
      if (canvas.hasPointerCapture(e.pointerId)) canvas.releasePointerCapture(e.pointerId);
      canvas.style.cursor = "grab";
      start();
    };
    const onLeave = () => {
      pointer = null;
      if (hoverIndex !== -1) {
        hoverIndex = -1;
        setHovered(null);
      }
      if (!raf) draw();
    };

    resize();
    draw();
    start();
    const resizeObserver = new ResizeObserver(() => {
      resize();
      draw();
    });
    resizeObserver.observe(canvas);
    const visibility = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      if (visible) start();
    });
    visibility.observe(canvas);
    canvas.addEventListener("pointerdown", onDown);
    canvas.addEventListener("pointermove", onMove);
    canvas.addEventListener("pointerup", onUp);
    canvas.addEventListener("pointercancel", onUp);
    canvas.addEventListener("pointerleave", onLeave);

    return () => {
      cancelAnimationFrame(raf);
      resizeObserver.disconnect();
      visibility.disconnect();
      canvas.removeEventListener("pointerdown", onDown);
      canvas.removeEventListener("pointermove", onMove);
      canvas.removeEventListener("pointerup", onUp);
      canvas.removeEventListener("pointercancel", onUp);
      canvas.removeEventListener("pointerleave", onLeave);
    };
  }, []);

  return (
    <div className={`relative ${className}`}>
      <canvas
        ref={canvasRef}
        role="img"
        aria-label="An example context graph linking Linear issues to GitHub pull requests and repositories"
        className="h-full w-full cursor-grab touch-pan-y"
      />
      <div
        aria-live="polite"
        className={`pointer-events-none absolute bottom-3 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-full border border-white/10 bg-zinc-950/80 px-3 py-1 text-xs text-zinc-200 backdrop-blur transition-opacity duration-200 ${
          hovered ? "opacity-100" : "opacity-0"
        }`}
      >
        {hovered && (
          <span className="flex items-center gap-2">
            <span className="h-1.5 w-1.5 rounded-full" style={{ background: `rgb(${COLORS[hovered.kind]})` }} />
            {hovered.label}
          </span>
        )}
      </div>
    </div>
  );
}

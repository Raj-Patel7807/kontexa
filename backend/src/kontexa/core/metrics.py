"""Lightweight Prometheus-compatible metrics registry for API and worker observability."""

from collections import defaultdict
from threading import Lock


class MetricsRegistry:
    """Thread-safe in-memory metrics registry supporting counters and latency summaries."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._counters: dict[str, dict[tuple[tuple[str, str], ...], int]] = defaultdict(
            lambda: defaultdict(int)
        )
        self._sums: dict[str, float] = defaultdict(float)
        self._counts: dict[str, int] = defaultdict(int)

    def inc(self, name: str, labels: dict[str, str] | None = None, value: int = 1) -> None:
        """Increment a named counter with optional sorted label pairs."""
        label_key = tuple(sorted((labels or {}).items()))
        with self._lock:
            self._counters[name][label_key] += value

    def observe(self, name: str, value: float) -> None:
        """Record a numeric observation (e.g., latency in milliseconds)."""
        with self._lock:
            self._sums[name] += value
            self._counts[name] += 1

    def render_prometheus(self) -> str:
        """Render all recorded metrics in Prometheus text exposition format."""
        lines: list[str] = []
        with self._lock:
            for name, series in sorted(self._counters.items()):
                lines.append(f"# TYPE {name} counter")
                for label_key, val in sorted(series.items()):
                    if label_key:
                        lbl_str = ",".join(f'{k}="{v}"' for k, v in label_key)
                        lines.append(f"{name}{{{lbl_str}}} {val}")
                    else:
                        lines.append(f"{name} {val}")
            for name, total in sorted(self._sums.items()):
                count = self._counts[name]
                lines.append(f"# TYPE {name} summary")
                lines.append(f"{name}_sum {total:.2f}")
                lines.append(f"{name}_count {count}")
        return "\n".join(lines) + ("\n" if lines else "")


# Global singleton metrics registry
metrics_registry = MetricsRegistry()

"""Metrics rendering."""

from kontexa.core.metrics import MetricsRegistry


class TestMetricsRegistry:
    """Verify Prometheus-compatible metrics recording and exposition."""

    def test_counter_and_summary_rendering(self) -> None:
        reg = MetricsRegistry()
        reg.inc("http_requests_total", {"method": "GET", "status": "200"})
        reg.inc("http_requests_total", {"method": "GET", "status": "200"}, value=2)
        reg.observe("http_request_duration_ms", 12.5)
        reg.observe("http_request_duration_ms", 7.5)

        output = reg.render_prometheus()
        assert "# TYPE http_requests_total counter" in output
        assert 'http_requests_total{method="GET",status="200"} 3' in output
        assert "http_request_duration_ms_sum 20.00" in output
        assert "http_request_duration_ms_count 2" in output

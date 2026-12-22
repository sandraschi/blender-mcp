"""The metrics server must not listen on the network unless asked to (Windows Firewall prompt)."""

import sys
from types import SimpleNamespace

import pytest

from blender_mcp.utils import telemetry


@pytest.mark.parametrize(("env", "addr"), [(None, "127.0.0.1"), ("192.0.2.1", "192.0.2.1")])
def test_metrics_server_bind_address(monkeypatch, env, addr):
    calls = []
    # prometheus_client is an optional extra, so stand in for the module itself.
    fake = SimpleNamespace(start_http_server=lambda *a, **k: calls.append((a, k)))
    monkeypatch.setitem(sys.modules, "prometheus_client", fake)
    monkeypatch.setattr(telemetry, "_metrics_initialized", True)
    monkeypatch.delenv("PROMETHEUS_HOST", raising=False)
    if env:
        monkeypatch.setenv("PROMETHEUS_HOST", env)

    telemetry.start_metrics_server(19091)

    assert calls == [((19091,), {"addr": addr})]

"""Bridge addon: concurrent clients each get their own task's result.

Before the handoff lock, two clients (an agent tool call and the dashboard's
status poll) shared one task slot and could read each other's output.
"""

from __future__ import annotations

import importlib.util
import sys
import threading
import time
import types
from pathlib import Path

import pytest

ADDON = Path(__file__).resolve().parent.parent / "addon" / "blender_bridge_addon.py"


@pytest.fixture
def addon(monkeypatch: pytest.MonkeyPatch):
    fake_bpy = types.ModuleType("bpy")
    fake_bpy.types = types.SimpleNamespace(AddonPreferences=object, Operator=object, Panel=object)
    fake_bpy.props = types.SimpleNamespace(StringProperty=lambda **_: None, IntProperty=lambda **_: None)
    monkeypatch.setitem(sys.modules, "bpy", fake_bpy)
    spec = importlib.util.spec_from_file_location("bridge_under_test", ADDON)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _main_thread(mod, stop: threading.Event) -> None:
    """Stands in for Blender's timer: runs pending tasks, slowly, like a real script."""
    while not stop.is_set():
        task = mod._pending_task
        if task is None:
            time.sleep(0.005)
            continue
        mod._pending_task = None
        time.sleep(0.03)
        mod._result_data = {"echo": task["code"], "_task": task["_task"]}
        mod._result_event.set()


def test_concurrent_clients_get_their_own_results(addon) -> None:
    stop = threading.Event()
    worker = threading.Thread(target=_main_thread, args=(addon, stop), daemon=True)
    worker.start()
    results: dict[int, dict | None] = {}

    def client(i: int) -> None:
        results[i] = addon._run_on_main({"code": f"job-{i}"}, timeout=10)

    clients = [threading.Thread(target=client, args=(i,)) for i in range(8)]
    for t in clients:
        t.start()
    for t in clients:
        t.join()
    stop.set()
    assert {i: r["echo"] for i, r in results.items()} == {i: f"job-{i}" for i in range(8)}
    assert all("_task" not in r for r in results.values())


def test_late_result_of_a_timed_out_task_is_not_taken(addon) -> None:
    assert addon._run_on_main({"code": "slow"}, timeout=0.05) is None  # nobody ran it
    stale = addon._pending_task
    addon._pending_task = None
    stop = threading.Event()

    def late_then_real() -> None:
        while addon._pending_task is None:
            time.sleep(0.002)
        task = addon._pending_task
        addon._pending_task = None
        addon._result_data = {"echo": stale["code"], "_task": stale["_task"]}  # the old task finishes late
        addon._result_event.set()
        time.sleep(0.02)
        addon._result_data = {"echo": task["code"], "_task": task["_task"]}
        addon._result_event.set()

    t = threading.Thread(target=late_then_real, daemon=True)
    t.start()
    assert addon._run_on_main({"code": "fresh"}, timeout=5) == {"echo": "fresh"}
    stop.set()

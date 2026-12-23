"""The bundled skills must ship with the package, be served, and only show calls that exist."""

import ast
import asyncio
import json
import re
from pathlib import Path

import pytest
from fastmcp import Client
from starlette.testclient import TestClient

import blender_mcp
import blender_mcp.server as srv

SKILLS_DIR = Path(blender_mcp.__file__).parent / "skills"
SKILL_NAMES = ["autonomous-modeling", "blender-expert", "pipeline-automation"]


def skill_text(name: str) -> str:
    return (SKILLS_DIR / name / "SKILL.md").read_text(encoding="utf-8")


def skill_calls(text: str) -> list[tuple[str, dict]]:
    """Every tool call shown in ```python blocks or `inline(code)`, plus blender_workflow steps."""
    blocks = re.findall(r"```python\n(.*?)```", text, re.S)
    inline = re.findall(r"`([a-z_0-9]+\([^`]*\))`", re.sub(r"```.*?```", "", text, flags=re.S))
    calls = []
    for source in blocks + inline:
        for stmt in ast.parse(source).body:
            assert isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call), f"not a plain call: {source}"
            call = stmt.value
            assert not call.args, f"positional argument in: {ast.unparse(call)}"
            kwargs = {k.arg: ast.literal_eval(k.value) for k in call.keywords}
            calls.append((call.func.id, kwargs))
            for step in kwargs.get("steps") or []:
                calls.append((step["tool"], {k: v for k, v in step.items() if k not in ("tool", "as", "if_result")}))
    return calls


def allowed_operations(prop: dict) -> list[str] | None:
    return prop.get("enum") or next((a["enum"] for a in prop.get("anyOf", []) if "enum" in a), None)


@pytest.fixture(scope="module")
def tools():
    async def load():
        async with Client(srv.app) as client:
            return {t.name: t for t in await client.list_tools()}

    return asyncio.run(load())


@pytest.mark.parametrize("name", SKILL_NAMES)
def test_skill_calls_match_registered_tools(name, tools):
    calls = skill_calls(skill_text(name))
    assert calls, "skill shows no tool calls"
    problems = []
    for tool, kwargs in calls:
        if tool not in tools:
            problems.append(f"no such tool: {tool}")
            continue
        schema = tools[tool].inputSchema
        props = schema["properties"]
        problems += [f"{tool}: no parameter {k!r}" for k in kwargs if k not in props]
        problems += [f"{tool}: missing {k!r}" for k in schema.get("required", []) if k not in kwargs]
        operation = kwargs.get("operation")
        if operation and "operation" in props:
            enum = allowed_operations(props["operation"])
            known = operation in enum if enum else re.search(rf"\b{operation}\b", tools[tool].description or "")
            if not known:
                problems.append(f"{tool}: no operation {operation!r}")
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("name", SKILL_NAMES)
def test_skill_names_only_real_tools(name, tools):
    named = set(re.findall(r"`((?:blender|manage|construct|script|scene|import|export)_[a-z_]+)`", skill_text(name)))
    operations = " ".join((t.description or "") + json.dumps(t.inputSchema) for t in tools.values())
    unknown = {n for n in named if n not in tools and not re.search(rf"\b{n}\b", operations)}
    assert not unknown


@pytest.mark.parametrize("name", SKILL_NAMES)
def test_skill_frontmatter_and_ascii(name):
    text = skill_text(name)
    match = re.match(r"---\nname: (\S+)\ndescription: (.+)\n---\n", text)
    assert match and match[1] == name
    assert match[2].startswith("Use when") and len(match[2]) <= 1024
    assert text.isascii()


def test_rest_lists_and_serves_the_bundled_skills():
    client = TestClient(srv.asgi_app)
    listed = client.get("/api/skills").json()
    assert sorted(s["name"] for s in listed["skills"]) == SKILL_NAMES
    assert listed["count"] == len(SKILL_NAMES)
    for name in SKILL_NAMES:
        body = client.get(f"/api/skills/{name}").json()
        assert body["content"].replace("\r\n", "\n") == skill_text(name)
    assert client.get("/api/skills/nope").status_code == 404


def test_chat_tool_uses_the_bundled_expert_skill():
    from blender_mcp.tools import chat_tools

    assert chat_tools._load_skill_context() == skill_text("blender-expert")


def run_workflow(monkeypatch, live: bool) -> dict:
    from blender_mcp.tools.workflow import workflow_tools

    async def fake_live() -> bool:
        return live

    monkeypatch.setattr(workflow_tools, "live_session_available", fake_live)

    async def run():
        async with Client(srv.app) as client:
            steps = [{"tool": "blender_help", "operation": "categories"}]
            reply = await client.call_tool("blender_workflow", {"operation": "execute", "steps": steps})
            return json.loads(reply.content[0].text)

    return asyncio.run(run())


def test_workflow_runs_its_steps(monkeypatch):
    result = run_workflow(monkeypatch, live=True)
    assert result["success"] is True
    assert result["results"][0]["tool"] == "blender_help"
    assert "warning" not in result


def test_workflow_warns_when_steps_cannot_share_a_scene(monkeypatch):
    assert "blender_session" in run_workflow(monkeypatch, live=False)["warning"]

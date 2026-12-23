"""Tools that ask the client's language model must work through a real FastMCP client, not only a mocked context."""

import asyncio

from fastmcp import Client

import blender_mcp.server as srv

SCRIPT = "import bpy\nbpy.ops.mesh.primitive_cube_add()\nobj = bpy.context.active_object\nobj.name = 'Stool'\n"


def test_construct_object_runs_the_script_the_client_wrote(monkeypatch):
    from blender_mcp.utils import blender_executor

    prompts, ran = [], []

    class Executor:
        async def execute_script(self, script, *args, **kwargs):
            ran.append(script)
            return 'CREATED_OBJECTS:["Stool"]'

    monkeypatch.setattr(blender_executor, "get_blender_executor", lambda *a, **k: Executor())

    async def model(messages, params, context):
        prompts.append(messages[0].content.text)
        return f"```python\n{SCRIPT}```"

    async def run():
        async with Client(srv.app, sampling_handler=model) as client:
            return (await client.call_tool("construct_object", {"description": "a wooden stool"})).content[0].text

    result = asyncio.run(run())
    assert '"success":true' in result.replace(" ", ""), result
    assert "a wooden stool" in prompts[0]
    assert any("primitive_cube_add" in script for script in ran)


def test_chat_answers_with_the_clients_model():
    async def model(messages, params, context):
        return "Use blender_mesh."

    async def run():
        async with Client(srv.app, sampling_handler=model) as client:
            return (await client.call_tool("ai_chat", {"message": "How do I make a cube?"})).content[0].text

    assert "Use blender_mesh." in asyncio.run(run())

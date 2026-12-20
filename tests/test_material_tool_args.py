"""blender_materials must call each material handler with arguments it accepts.

The handlers are replaced by autospecced mocks, so a keyword the real handler
does not take raises TypeError here exactly as it would in Blender. Regression:
create_wood passed base_color to create_wood_material and failed on every call.
"""

from __future__ import annotations

import json
from unittest.mock import create_autospec, patch

import pytest

from blender_mcp.handlers import material_handler

_OPS = {
    "create_fabric": "create_fabric_material",
    "create_metal": "create_metal_material",
    "create_wood": "create_wood_material",
    "create_glass": "create_glass_material",
    "create_ceramic": "create_ceramic_material",
}


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", sorted(_OPS))
async def test_tool_arguments_match_handler(operation: str):
    from blender_mcp.app import get_app

    name = _OPS[operation]
    mock = create_autospec(getattr(material_handler, name), return_value="ok")
    with patch.object(material_handler, name, mock):
        result = await get_app().call_tool(
            "blender_materials", {"operation": operation, "name": "M", "base_color": [0.2, 0.4, 0.6]}
        )
    text = result.content[0].text if hasattr(result, "content") else str(result)
    assert mock.await_count == 1, text
    assert "unexpected keyword" not in text, text
    if operation == "create_glass":  # the glass handler takes the colour as `color`
        assert mock.await_args.kwargs["color"] == (0.2, 0.4, 0.6)
    json.dumps(text)  # result is plain text/JSON, not an exception repr

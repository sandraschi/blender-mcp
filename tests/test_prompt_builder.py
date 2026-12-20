"""Prompt builder (projects/prompt.py): plan checking without a model or Blender."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

from blender_mcp.projects import depot, prompt
from blender_mcp.projects.llm import LLMConfig

PARAMS = {
    "blender_furniture": {"operation", "name", "location", "style", "material", "length", "width", "height"},
    "blender_materials": {"operation", "name", "object_name", "material_name", "wood_type", "base_color"},
    "blender_mesh": {"operation", "name", "location", "scale"},
    "blender_transform": {"operation", "object_names", "x", "y", "z"},
    "blender_modifiers": {"operation", "object_name", "levels"},
    "blender_lighting": {"operation", "light_name", "location", "energy"},
    "blender_camera": {"operation", "camera_name", "location", "target_location"},
}


def _check(raw):
    return prompt._check_step(raw, PARAMS, ai_ok=False)


class TestParse:
    def test_fenced_reply_with_trailing_comma(self):
        text = 'Here you go:\n```json\n{"title": "x", "steps": [{"tool": "a"},]}\n```'
        assert prompt._parse_json(text) == {"title": "x", "steps": [{"tool": "a"}]}

    def test_reasoning_block_is_ignored(self):
        assert prompt._parse_json('<think>{"no": 1}</think>{"title": "t", "steps": []}')["title"] == "t"

    def test_no_json(self):
        with pytest.raises(ValueError):
            prompt._parse_json("sorry, I can't")


class TestCheckStep:
    def test_unknown_tool_or_operation_is_dropped(self):
        assert _check({"tool": "blender_shutdown", "args": {"operation": "shutdown"}}) == (
            [],
            "blender_shutdown.shutdown is not available",
        )
        steps, why = _check({"tool": "blender_mesh", "args": {"operation": "extrude", "name": "a"}})
        assert steps == [] and "not available" in why

    def test_unknown_params_stripped_and_vectors_coerced(self):
        steps, why = _check(
            {
                "title": "Box",
                "tool": "blender_mesh",
                "args": {
                    "operation": "create_cube",
                    "name": "Box",
                    "location": [1, 2, "3"],
                    "colour": "red",
                    "scale": 2,
                },
            }
        )
        assert why is None
        assert steps[0]["args"] == {
            "operation": "create_cube",
            "name": "Box",
            "location": [1.0, 2.0, 3.0],
            "scale": [2.0, 2.0, 2.0],
        }

    def test_flat_form_accepted(self):
        steps, _ = _check({"tool": "blender_lighting", "operation": "create_sun", "light_name": "S", "energy": 2})
        assert steps[0]["args"] == {"operation": "create_sun", "light_name": "S", "energy": 2}

    def test_missing_required_is_dropped(self):
        steps, why = _check({"tool": "blender_materials", "args": {"operation": "assign_to_object"}})
        assert steps == [] and "object_name" in why

    def test_assign_to_several_objects_expands(self):
        steps, why = _check(
            {
                "title": "Walnut",
                "tool": "blender_materials",
                "args": {"operation": "assign_to_object", "object_names": ["Sofa", "Table"], "material_name": "W"},
            }
        )
        assert why is None
        assert [s["args"]["object_name"] for s in steps] == ["Sofa", "Table"]
        assert steps[1]["title"] == "Walnut (2/2)"

    def test_unknown_furniture_style_and_material_mapped(self):
        steps, _ = _check(
            {
                "tool": "blender_furniture",
                "args": {"operation": "create_room", "name": "R", "style": "japanese", "material": "hinoki"},
            }
        )
        assert steps[0]["args"]["style"] == "minimalist" and steps[0]["args"]["material"] == "wood"

    def test_values_coerced_to_schema_types(self):
        typed = {
            "blender_lighting": {"operation": "string", "light_name": "string", "size": "number", "energy": "number"}
        }
        steps, _ = prompt._check_step(
            {
                "tool": "blender_lighting",
                "args": {"operation": "create_area", "light_name": "L", "size": [6, 3], "energy": "400"},
            },
            typed,
            ai_ok=False,
        )
        assert steps[0]["args"]["size"] == 6.0 and steps[0]["args"]["energy"] == 400.0
        assert prompt._coerce(2.6, "integer") == 3
        assert prompt._coerce("yes", "boolean") is True
        assert prompt._coerce({"a": 1}, "string") is None
        assert prompt._json_type({"anyOf": [{"type": "number"}, {"type": "null"}]}) == "number"

    def test_transform_written_like_other_tools_is_translated(self):
        params = {"blender_transform": {"operation", "object_names", "x", "y", "z", "rotation_z"}}
        steps, why = prompt._check_step(
            {
                "tool": "blender_transform",
                "args": {
                    "operation": "set_location",
                    "object_name": "Roof",
                    "location": [1, 2, 3],
                    "rotation": [0, 0, 45],
                },
            },
            params,
            ai_ok=False,
        )
        assert why is None
        assert steps[0]["args"] == {
            "operation": "set_location",
            "object_names": ["Roof"],
            "x": 1.0,
            "y": 2.0,
            "z": 3.0,
            "rotation_z": 45.0,
        }

    def test_text_to_3d_needs_a_backend(self):
        steps, why = _check({"tool": "blender_ai_generate", "args": {"operation": "generate", "prompt": "donkey"}})
        assert steps == [] and "not configured" in why


def _step(tool, **args):
    return {"title": tool, "say": "", "tool": tool, "args": args}


class TestFixups:
    def test_light_and_camera_added(self):
        steps = [_step("blender_mesh", operation="create_cube", name="A")]
        notes = prompt._ensure_light_and_camera(steps)
        assert [s["tool"] for s in steps] == ["blender_mesh", "blender_lighting", "blender_camera"]
        assert len(notes) == 2

    def test_fit_to_room_clamps_furniture_lights_camera(self):
        steps = [
            _step("blender_furniture", operation="create_room", name="R", length=6, width=4, height=2.8),
            _step("blender_furniture", operation="create_cabinet", name="Credenza", location=[0, 3.5, 0]),
            _step("blender_lighting", operation="create_point", light_name="Lamp", location=[0, 0, 3.0]),
            _step("blender_lighting", operation="create_sun", light_name="Sun", location=[9, 9, 9]),
            _step("blender_camera", operation="create_camera", camera_name="Cam", location=[-5, 0, 1.6]),
        ]
        notes = prompt._fit_to_room(steps)
        assert steps[1]["args"]["location"] == [0, 1.6, 0]
        assert steps[2]["args"]["location"] == [0, 0, 2.6]
        assert steps[3]["args"]["location"] == [9, 9, 9]  # the sun stays outside
        assert steps[4]["args"]["location"] == [-2.7, 0, 1.6]
        assert notes == ["Moved inside the room: Credenza, Lamp, Cam."]

    def test_no_room_no_change(self):
        steps = [_step("blender_mesh", operation="create_cube", name="A", location=[50, 0, 0])]
        assert prompt._fit_to_room(steps) == []


class TestPlan:
    @pytest.mark.asyncio
    async def test_plan_from_model_reply(self):
        reply = json.dumps(
            {
                "title": "Tiny scene",
                "steps": [
                    {"title": "Box", "tool": "blender_mesh", "args": {"operation": "create_cube", "name": "Box"}},
                    {"title": "Bad", "tool": "nope", "args": {"operation": "x"}},
                ],
            }
        )
        cfg = LLMConfig("http://127.0.0.1:1234/v1", "m", source="lmstudio")
        with (
            patch("blender_mcp.projects.llm.resolve", AsyncMock(return_value=cfg)),
            patch("blender_mcp.projects.llm.chat", AsyncMock(return_value=reply)) as chat,
            patch("blender_mcp.projects.prompt.reset_scene", AsyncMock(return_value="started")),
            patch("blender_mcp.projects.prompt._param_names", AsyncMock(return_value=PARAMS)),
            patch("blender_mcp.projects.prompt._ai_backends", return_value=[]),
        ):
            snap = await prompt.plan("a box")
        assert chat.await_args.kwargs["json_schema"] is prompt.PLAN_SCHEMA
        assert snap["title"] == "Tiny scene" and snap["prepared"] and snap["next"] == 0
        assert [s["tool"] for s in snap["steps"]] == ["blender_mesh", "blender_lighting", "blender_camera"]
        assert any("nope.x" in n for n in snap["notes"])
        assert snap["model"]["model"] == "m"

    @pytest.mark.asyncio
    async def test_empty_prompt(self):
        with pytest.raises(depot.DepotError):
            await prompt.plan("   ")

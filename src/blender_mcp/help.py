"""Catalog behind blender_help, read from the registered tools so it cannot go stale."""

from dataclasses import dataclass
from typing import Any

OTHER = "Other"

# Tool module (last part, without "_tools") -> category. test_help_workflow_particles.py fails on a missing one.
_MODULES = {
    "Scene": "scene transform selection camera lighting",
    "Modeling": "mesh modifiers modifier sculpt furniture geonodes construct uv grease_pencil",
    "Materials": "material shader texture materials_baking atlasing",
    "Animation": "animation rigging shapekeys physics particle",
    "Rendering": "render compositor vse vision_refine",
    "Assets and files": "import export export_presets download asset_library repository addon batch splatting vrm_metadata validation",
    "AI": "agentic ai_generate chat llm_discovery",
    "Scripts and jobs": "scripting workflow job api_docs",
    "Server": "session status config log help",
}
_CATEGORY_OF = {module: category for category, modules in _MODULES.items() for module in modules.split()}


@dataclass(frozen=True)
class ToolInfo:
    """One registered tool."""

    name: str
    category: str
    description: str
    parameters: dict[str, Any]
    required: tuple[str, ...]

    @property
    def summary(self) -> str:
        """First line of the description."""
        return next((line.strip() for line in self.description.splitlines() if line.strip()), "")


async def load_catalog(app: Any) -> dict[str, list[ToolInfo]]:
    """Return the registered tools by category, both sorted by name."""
    catalog: dict[str, list[ToolInfo]] = {}
    for tool in sorted(await app.list_tools(), key=lambda t: t.name):
        module = getattr(getattr(tool, "fn", None), "__module__", "").rsplit(".", 1)[-1].removesuffix("_tools")
        schema = tool.parameters or {}
        info = ToolInfo(
            name=tool.name,
            category=_CATEGORY_OF.get(module, OTHER),
            description=tool.description or "",
            parameters=schema.get("properties", {}),
            required=tuple(schema.get("required", ())),
        )
        catalog.setdefault(info.category, []).append(info)
    return dict(sorted(catalog.items()))


def _heading(text: str, mark: str = "=") -> str:
    return f"{text}\n{mark * len(text)}\n"


def _type_name(schema: dict[str, Any]) -> str:
    if "enum" in schema:
        return " | ".join(str(value) for value in schema["enum"])
    if "anyOf" in schema:
        return " or ".join(_type_name(option) for option in schema["anyOf"] if option.get("type") != "null")
    return schema.get("type", "any")


def format_tool(tool: ToolInfo) -> str:
    """Full description and parameters of one tool."""
    text = f"{_heading(f'Tool: {tool.name}')}\nCategory: {tool.category}\n\n{tool.description.strip()}\n\nParameters:\n"
    for name, schema in tool.parameters.items():
        need = "required" if name in tool.required else f"default {schema.get('default')!r}"
        text += f"  - {name}: {_type_name(schema)} ({need})\n"
        if schema.get("description"):
            text += f"    {schema['description']}\n"
    return text


def format_list(catalog: dict[str, list[ToolInfo]]) -> str:
    """Every tool with its one-line summary, grouped by category."""
    text = ""
    for category, tools in catalog.items():
        text += _heading(f"{category} ({len(tools)})", "-")
        text += "".join(f"  - {tool.name}: {tool.summary}\n" for tool in tools) + "\n"
    total = sum(len(tools) for tools in catalog.values())
    return f"{text}Total: {total} tools in {len(catalog)} categories"


def format_categories(catalog: dict[str, list[ToolInfo]]) -> str:
    """Category names with their tool names."""
    return "\n".join(
        f"{category} ({len(tools)}): {', '.join(t.name for t in tools)}" for category, tools in catalog.items()
    )


def find_tool(catalog: dict[str, list[ToolInfo]], name: str) -> ToolInfo | None:
    """Look a tool up by its exact name."""
    return next((tool for tools in catalog.values() for tool in tools if tool.name == name), None)


def only_category(catalog: dict[str, list[ToolInfo]], category: str) -> dict[str, list[ToolInfo]]:
    """Reduce the catalog to one category, ignoring case. Empty when there is no such category."""
    return {name: tools for name, tools in catalog.items() if name.lower() == category.lower()}


def search(catalog: dict[str, list[ToolInfo]], query: str) -> str:
    """Tools whose name, description or operations contain the query; name matches first."""
    needle = query.lower()
    hits = []
    for tool in (tool for tools in catalog.values() for tool in tools):
        if needle in tool.name.lower():
            hits.append((0, tool, tool.summary))
        elif needle in f"{tool.description} {tool.parameters}".lower():
            line = next((ln.strip("- ").strip() for ln in tool.description.splitlines() if needle in ln.lower()), "")
            hits.append((1, tool, line or tool.summary))
    if not hits:
        return f"No tool matches '{query}'. Try blender_help(operation='list_tools')."
    hits.sort(key=lambda hit: (hit[0], hit[1].name))
    return f"{len(hits)} tools match '{query}':\n" + "".join(f"  - {tool.name}: {line}\n" for _, tool, line in hits)

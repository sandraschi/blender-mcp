"""Compositor operations handler for Blender MCP."""

import logging
from enum import StrEnum
from typing import Any

from ..compat import *

logger = logging.getLogger(__name__)
from ..decorators import blender_operation
from ..utils.blender_executor import get_blender_executor

_executor = get_blender_executor()


class CompositorNodeType(StrEnum):
    """Common compositor node types."""

    BLUR = "CompositorNodeBlur"
    RGB = "CompositorNodeRGB"
    MIX = "CompositorNodeMixRGB"
    ALPHA_OVER = "CompositorNodeAlphaOver"
    GLOW = "CompositorNodeGlare"
    COLOR_BALANCE = "CompositorNodeColorBalance"
    LENS_DIST = "CompositorNodeLensdist"
    VECTOR_BLUR = "CompositorNodeVecBlur"
    DEFOCUS = "CompositorNodeBokehBlur"
    CORNER_PIN = "CompositorNodeCornerPin"
    CRYPTOMATTE = "CompositorNodeCryptomatteV2"
    DENOISE = "CompositorNodeDenoise"
    DIFF_MATTE = "CompositorNodeDiffMatte"
    DILATE_ERODE = "CompositorNodeDilateErode"
    DIRECTIONAL_BLUR = "CompositorNodeDBlur"
    DISPLACE = "CompositorNodeDisplace"
    DISTORT = "CompositorNodeMapUV"
    ELLIPSE_MASK = "CompositorNodeEllipseMask"
    FILTER = "CompositorNodeFilter"
    FLIP = "CompositorNodeFlip"
    GAMMA = "CompositorNodeGamma"
    HUE_SAT = "CompositorNodeHueSat"
    ID_MASK = "CompositorNodeIDMask"
    INVERT = "CompositorNodeInvert"
    KEYING = "CompositorNodeKeying"
    KEYING_SCREEN = "CompositorNodeKeyingScreen"
    LENSDIST = "CompositorNodeLensdist"
    LEVELS = "CompositorNodeLevels"
    LUMA_MATTE = "CompositorNodeLumaMatte"
    MAP_RANGE = "CompositorNodeMapRange"
    MAP_VALUE = "CompositorNodeMapValue"
    MASK = "CompositorNodeMask"
    MATH = "CompositorNodeMath"
    MOVIECLIP = "CompositorNodeMovieClip"
    MOVIEDISTORTION = "CompositorNodeMovieDistortion"
    NORMAL = "CompositorNodeNormal"
    NORMALIZE = "CompositorNodeNormalize"
    PIXELATE = "CompositorNodePixelate"
    PREMULKEY = "CompositorNodePremulKey"
    RGBTOBW = "CompositorNodeRGBToBW"
    ROTATE = "CompositorNodeRotate"
    SCALE = "CompositorNodeScale"
    SEPARATE_XYZ = "CompositorNodeSeparateXYZ"
    SEPCOMBINE_XYZ = "CompositorNodeCombineXYZ"
    SEPARATE_COLOR = "CompositorNodeSepRGBA"
    SEPCOMBINE_COLOR = "CompositorNodeCombRGBA"
    SEPARATE_HSVA = "CompositorNodeSepHSVA"
    SEPCOMBINE_HSVA = "CompositorNodeCombHSVA"
    SEPARATE_HSI = "CompositorNodeSepHSI"
    SEPCOMBINE_HSI = "CompositorNodeCombHSI"
    SEPARATE_HSL = "CompositorNodeSepHSL"
    SEPCOMBINE_HSL = "CompositorNodeCombHSL"
    SEPARATE_YCCA = "CompositorNodeSepYCCA"
    SEPCOMBINE_YCCA = "CompositorNodeCombYCCA"
    SEPARATE_YUVA = "CompositorNodeSepYUVA"
    SEPCOMBINE_YUVA = "CompositorNodeCombYUVA"
    SET_ALPHA = "CompositorNodeSetAlpha"
    SPLITVIEWER = "CompositorNodeSplitViewer"
    STABILIZE2D = "CompositorNodeStabilize"
    SUNBEAMS = "CompositorNodeSunBeams"
    TEXTURE = "CompositorNodeTexture"
    TONEMAP = "CompositorNodeTonemap"
    TRACKPOS = "CompositorNodeTrackPos"
    TRANSFORM = "CompositorNodeTransform"
    TRANSLATE = "CompositorNodeTranslate"
    VALTORGB = "CompositorNodeValToRGB"
    VECBLUR = "CompositorNodeVecBlur"
    VECTORMATH = "CompositorNodeVectorBlur"
    VIEW_LEVELS = "CompositorNodeViewLevels"
    ZCOMBINE = "CompositorNodeZcombine"
    ZCOMBINE_VEC = "CompositorNodeZcombineVector"
    ZCOMBINE_NORMAL = "CompositorNodeZcombineNormal"
    ZCOMBINE_ALPHA = "CompositorNodeZcombineAlpha"
    ZCOMBINE_DIFF = "CompositorNodeZcombineDiff"
    ZCOMBINE_PREMUL = "CompositorNodeZcombinePremul"
    ZCOMBINE_ALPHA_PREMUL = "CompositorNodeZcombineAlphaPremul"
    ZCOMBINE_NORMAL_PREMUL = "CompositorNodeZcombineNormalPremul"
    ZCOMBINE_DIFF_PREMUL = "CompositorNodeZcombineDiffPremul"
    ZCOMBINE_ALPHA_DIFF_PREMUL = "CompositorNodeZcombineAlphaDiffPremul"
    ZCOMBINE_NORMAL_DIFF_PREMUL = "CompositorNodeZcombineNormalDiffPremul"


@blender_operation("enable_compositor", log_args=True)
async def enable_compositor(use_nodes: bool = True, use_sequencer: bool = False, **kwargs: Any) -> dict[str, Any]:
    """Enable the compositor and configure basic settings."""
    script = f"""

def enable_compositor():
    scene = bpy.context.scene
    scene.render.use_compositing = {use_nodes!r}
    scene.render.use_sequencer = {use_sequencer!r}
    if not {use_nodes!r}:
        return {{'status': 'SUCCESS', 'use_nodes': False, 'use_sequencer': scene.render.use_sequencer}}

    # Fresh tree: Render Layers -> output (Composite <5.0, Group Output 5.x)
    tree = _mcp_comp_tree(scene, create=True)
    for node in list(tree.nodes):
        tree.nodes.remove(node)
    input_node = tree.nodes.new('CompositorNodeRLayers')
    input_node.location = (-200, 0)
    output_node = _mcp_comp_output(tree)
    output_node.location = (200, 0)
    tree.links.new(input_node.outputs['Image'], output_node.inputs[0])

    return {{
        'status': 'SUCCESS',
        'use_nodes': True,
        'tree': tree.name,
        'use_sequencer': scene.render.use_sequencer
    }}

try:
    result = enable_compositor()
except Exception as e:
    result = {{'status': 'ERROR', 'error': str(e)}}

print(str(result))
"""
    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to enable compositor: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("add_compositor_node", log_args=True)
async def add_compositor_node(
    node_type: CompositorNodeType | str,
    node_name: str | None = None,
    location: tuple[float, float] = (0.0, 0.0),
    **kwargs: Any,
) -> dict[str, Any]:
    """Add a node to the compositor."""
    script = f"""

def add_node():
    scene = bpy.context.scene
    tree = _mcp_comp_tree(scene, create=True)

    # Blender 5.0 replaced several compositor-only nodes with the shared
    # shader-style nodes; map the old ids so existing callers keep working.
    aliases = {{
        'CompositorNodeMixRGB': ('ShaderNodeMix', {{'data_type': 'RGBA'}}),
        'CompositorNodeMath': ('ShaderNodeMath', {{}}),
        'CompositorNodeMapRange': ('ShaderNodeMapRange', {{}}),
        'CompositorNodeValToRGB': ('ShaderNodeValToRGB', {{}}),
        'CompositorNodeCombineXYZ': ('ShaderNodeCombineXYZ', {{}}),
        'CompositorNodeSeparateXYZ': ('ShaderNodeSeparateXYZ', {{}}),
        'CompositorNodeCombRGBA': ('CompositorNodeCombineColor', {{'mode': 'RGB'}}),
        'CompositorNodeCombHSVA': ('CompositorNodeCombineColor', {{'mode': 'HSV'}}),
        'CompositorNodeCombYUVA': ('CompositorNodeCombineColor', {{'mode': 'YUV'}}),
        'CompositorNodeCombYCCA': ('CompositorNodeCombineColor', {{'mode': 'YCC'}}),
        'CompositorNodeSepRGBA': ('CompositorNodeSeparateColor', {{'mode': 'RGB'}}),
        'CompositorNodeSepHSVA': ('CompositorNodeSeparateColor', {{'mode': 'HSV'}}),
        'CompositorNodeSepYUVA': ('CompositorNodeSeparateColor', {{'mode': 'YUV'}}),
        'CompositorNodeSepYCCA': ('CompositorNodeSeparateColor', {{'mode': 'YCC'}}),
    }}
    requested = '{node_type}'
    node_id, presets = requested, {{}}
    if not hasattr(bpy.types, node_id) and node_id in aliases:
        node_id, presets = aliases[node_id]
    if not hasattr(bpy.types, node_id):
        return {{'status': 'ERROR', 'error': f"Node type '{{requested}}' does not exist in Blender {{bpy.app.version_string}}"}}

    # Create the node
    node = tree.nodes.new(node_id)
    for key, value in presets.items():
        setattr(node, key, value)
    if '{node_name}':
        node.name = '{node_name}'
    node.location = {list(location)}

    # Set node properties from kwargs
    for key, value in {kwargs}.items():
        if hasattr(node, key):
            try:
                setattr(node, key, value)
            except Exception as e:
                print(f"Could not set {{key}}: {{str(e)}}")

    return {{
        'status': 'SUCCESS',
        'node_name': node.name,
        'node_type': node.type,
        'location': node.location[:]  # Convert to list for JSON serialization
    }}

try:
    result = add_node()
except Exception as e:
    result = {{'status': 'ERROR', 'error': str(e)}}

print(str(result))
"""
    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to add compositor node: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("connect_compositor_nodes", log_args=True)
async def connect_compositor_nodes(
    from_node: str, from_socket: str, to_node: str, to_socket: str, **kwargs: Any
) -> dict[str, Any]:
    """Connect two nodes in the compositor."""
    script = f"""

def connect_nodes():
    scene = bpy.context.scene
    tree = _mcp_comp_tree(scene, create=False)
    if tree is None:
        return {{'status': 'ERROR', 'error': 'Compositor not enabled'}}

    # Get the nodes
    node_from = tree.nodes.get('{from_node}')
    node_to = tree.nodes.get('{to_node}')

    if not node_from or not node_to:
        return {{'status': 'ERROR', 'error': 'One or both nodes not found'}}

    # Get the sockets
    socket_from = None
    socket_to = None

    # Check outputs
    for output in node_from.outputs:
        if output.name == '{from_socket}':
            socket_from = output
            break

    # Check inputs
    for input in node_to.inputs:
        if input.name == '{to_socket}':
            socket_to = input
            break

    if not socket_from or not socket_to:
        return {{'status': 'ERROR', 'error': 'One or both sockets not found'}}

    # Connect the nodes
    tree.links.new(socket_from, socket_to)

    return {{
        'status': 'SUCCESS',
        'connection': {{
            'from': f"{{node_from.name}}.{{socket_from.name}}",
            'to': f"{{node_to.name}}.{{socket_to.name}}"
        }}
    }}

try:
    result = connect_nodes()
except Exception as e:
    result = {{'status': 'ERROR', 'error': str(e)}}

print(str(result))
"""
    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to connect compositor nodes: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("create_glow_effect", log_args=True)
async def create_glow_effect(threshold: float = 0.8, size: int = 10, quality: int = 2, **kwargs: Any) -> dict[str, Any]:
    """Create a glow effect in the compositor."""
    script = f"""

def create_glow():
    scene = bpy.context.scene
    scene.render.use_compositing = True
    tree = _mcp_comp_tree(scene, create=True)

    # Get or create input and output nodes
    rl_node = next((n for n in tree.nodes if n.type == 'R_LAYERS'), None)
    if not rl_node:
        rl_node = tree.nodes.new('CompositorNodeRLayers')
        rl_node.location = (-400, 0)
    output_node = _mcp_comp_output(tree)
    output_node.location = (400, 0)

    # Glare's Image output is the input with the glow added, so it feeds the
    # output directly. 5.x exposes its settings as input sockets (menu values
    # are display names, Size is a 0..1 factor); 4.x uses node properties.
    glare_node = tree.nodes.new('CompositorNodeGlare')
    glare_node.location = (0, 0)
    quality_idx = max(0, min(2, {int(quality)}))
    if 'Type' in glare_node.inputs:
        glare_node.inputs['Type'].default_value = 'Fog Glow'
        glare_node.inputs['Quality'].default_value = ('Low', 'Medium', 'High')[quality_idx]
        glare_node.inputs['Threshold'].default_value = {float(threshold)}
        glare_node.inputs['Size'].default_value = max(0.0, min(1.0, {int(size)} / 10.0))
    else:
        glare_node.glare_type = 'FOG_GLOW'
        glare_node.quality = ('LOW', 'MEDIUM', 'HIGH')[quality_idx]
        glare_node.threshold = {float(threshold)}
        glare_node.size = max(6, min(9, {int(size)}))

    links = tree.links
    links.new(rl_node.outputs['Image'], glare_node.inputs['Image'])
    links.new(glare_node.outputs['Image'], output_node.inputs[0])

    return {{
        'status': 'SUCCESS',
        'nodes_created': [glare_node.name],
        'tree': tree.name
    }}

try:
    result = create_glow()
except Exception as e:
    result = {{'status': 'ERROR', 'error': str(e)}}

print(str(result))
"""
    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to create glow effect: {e!s}")
        return {"status": "ERROR", "error": str(e)}

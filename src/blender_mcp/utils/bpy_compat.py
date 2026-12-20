"""bpy compatibility prelude shared by every generated Blender script.

Blender 5.0 removed several Python APIs the handlers use (verified against
4.4.0 and 5.3.1 with a probe script, 2026-12-20):

- ``SequenceEditor.sequences`` / ``sequences_all`` -> ``strips`` / ``strips_all``
- ``Action.fcurves`` -> layered actions (channelbag per action slot)
- ``Scene.node_tree`` (compositor) -> ``Scene.compositing_node_group``
- ``CompositorNodeComposite`` -> a Group Output node with an Image socket
- render engine ``BLENDER_EEVEE_NEXT`` (4.2-4.4) -> ``BLENDER_EEVEE`` (5.x)
- strip ``frame_final_start``/``frame_final_end`` -> ``left_handle``/``right_handle``
  (5.1; old names removed in 6.0; same results, checked on 5.3.1)

The prelude defines small ``_mcp_*`` helpers that pick whichever API the
running Blender has, so one script works on 4.2 LTS through 5.x. It is
prepended at the transport layer (headless executor, socket bridge, HTTP
poll bridge); handlers just call the helpers.
"""

PRELUDE_MARKER = "# --- blender-mcp bpy compat prelude ---"

BPY_COMPAT_PRELUDE = f'''{PRELUDE_MARKER}
import bpy
import bpy as _mcp_bpy

# Many handlers template booleans as ``{{str(flag).lower()}}``, which emits JSON-style
# ``true``/``false`` into Python (about 160 sites in 14 handlers, NameError on every
# Blender version). Aliasing them here makes those scripts valid without touching
# sites where the lowercase text sits inside a string literal on purpose.
true, false = True, False


def _mcp_strips(ed):
    """Top-level strips of a sequence editor (5.x ``strips``, older ``sequences``)."""
    return ed.strips if hasattr(ed, "strips") else ed.sequences


def _mcp_strips_all(ed):
    """All strips including meta contents (5.x ``strips_all``, older ``sequences_all``)."""
    return ed.strips_all if hasattr(ed, "strips_all") else ed.sequences_all


def _mcp_handle_attr(strip, side):
    """Strip handle frame property: 5.1+ ``left_handle``/``right_handle``, older
    ``frame_final_start``/``frame_final_end`` (deprecated in 5.1, removed in 6.0)."""
    new = "left_handle" if side == "left" else "right_handle"
    return new if hasattr(strip, new) else ("frame_final_start" if side == "left" else "frame_final_end")


def _mcp_hstart(strip):
    return getattr(strip, _mcp_handle_attr(strip, "left"))


def _mcp_hend(strip):
    return getattr(strip, _mcp_handle_attr(strip, "right"))


def _mcp_set_hstart(strip, frame):
    setattr(strip, _mcp_handle_attr(strip, "left"), frame)


def _mcp_set_hend(strip, frame):
    setattr(strip, _mcp_handle_attr(strip, "right"), frame)


def _mcp_new_effect(col, name, effect_type, channel, frame_start, length, input1=None, input2=None):
    """``new_effect`` across versions: 5.x takes ``length``/``input1``/``input2``,
    4.x takes ``frame_end``/``seq1``/``seq2``. Inputs are passed only when given."""
    params = {{p.identifier for p in col.bl_rna.functions["new_effect"].parameters}}
    kw = {{"name": name, "type": effect_type, "channel": channel, "frame_start": frame_start}}
    if "length" in params:
        kw["length"] = length
    else:
        kw["frame_end"] = frame_start + length
    first, second = ("input1", "input2") if "input1" in params else ("seq1", "seq2")
    if input1 is not None:
        kw[first] = input1
    if input2 is not None:
        kw[second] = input2
    if input1 is not None and "length" in params:
        kw.pop("length")  # effects with inputs take their length from the inputs
    return col.new_effect(**kw)


def _mcp_fcurves(anim_data):
    """F-curves of the action on ``anim_data``; empty list when there is none."""
    if anim_data is None or anim_data.action is None:
        return []
    act = anim_data.action
    if hasattr(act, "fcurves"):
        return act.fcurves
    from bpy_extras import anim_utils

    slot = getattr(anim_data, "action_slot", None)
    if slot is None:
        return []
    bag = anim_utils.action_get_channelbag_for_slot(act, slot)
    return bag.fcurves if bag else []


def _mcp_comp_tree(scene, create=True):
    """Compositor node tree (5.x ``compositing_node_group``, older ``node_tree``)."""
    if hasattr(scene, "compositing_node_group"):
        tree = scene.compositing_node_group
        if tree is None and create:
            tree = _mcp_bpy.data.node_groups.new("Compositor", "CompositorNodeTree")
            scene.compositing_node_group = tree
        return tree
    if create and not scene.use_nodes:
        scene.use_nodes = True
    return scene.node_tree


def _mcp_comp_output(tree):
    """Final compositor output node, created if missing; link the image to ``inputs[0]``."""
    if hasattr(_mcp_bpy.types, "CompositorNodeComposite"):
        node = next((n for n in tree.nodes if n.type == "COMPOSITE"), None)
        return node or tree.nodes.new("CompositorNodeComposite")
    has_out = any(
        i.item_type == "SOCKET" and i.in_out == "OUTPUT" for i in tree.interface.items_tree
    )
    if not has_out:
        tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    node = next((n for n in tree.nodes if n.type == "GROUP_OUTPUT"), None)
    return node or tree.nodes.new("NodeGroupOutput")


_mcp_skipped = []


def _mcp_set(obj, attr, value):
    """Set ``obj.attr`` when this Blender has it; record and skip removed settings."""
    if hasattr(obj, attr):
        setattr(obj, attr, value)
        return True
    _mcp_skipped.append(f"{{type(obj).__name__}}.{{attr}}")
    return False


def _mcp_set_file_format(image_settings, file_format):
    """Set an output file format; 5.x needs ``media_type='VIDEO'`` before ``FFMPEG``."""
    if hasattr(image_settings, "media_type"):
        image_settings.media_type = "VIDEO" if file_format == "FFMPEG" else "IMAGE"
    image_settings.file_format = file_format


def _mcp_eevee_engine():
    """Render engine id for EEVEE on this Blender version."""
    prop = _mcp_bpy.context.scene.render.bl_rna.properties["engine"]
    ids = {{item.identifier for item in prop.enum_items}}
    return "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in ids else "BLENDER_EEVEE"


# --- end prelude ---
'''


def with_compat(script: str) -> str:
    """Return ``script`` with the compat prelude prepended exactly once."""
    if PRELUDE_MARKER in script:
        return script
    return BPY_COMPAT_PRELUDE + "\n" + script

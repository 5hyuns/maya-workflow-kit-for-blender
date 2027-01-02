"""Owner rows (see tests/test_owner_routes.py) for a joint's Rotate curves holding its Rotate values: every way to
make or orient a joint rolls its bone with the one roll rule (joint_frames.fit_roll); every copy onto the animation
clipboard names a curve by its channel (cb_nodes.curve_channel) and every paste finds the target's curve for that
channel (key_scope.clip_curve)."""
import bpy

import kit  # noqa: F401
import test_graph_joint_rotate_parity_one_rule as gj
import test_owner_routes as orr

cmds = gj.cmds


def _chain():
    gj._clean()
    arm = gj._make("Joint Tool along +X")
    gj._pose(arm, arm.pose.bones["joint1"])
    return arm


def _keyed():
    """A keyed joint picked alone; the clipboard empty."""
    arm, pb = gj._source()
    gj.key_scope._CLIPBOARD.update(nodes=[], span=0.0, start=0.0)
    return arm, pb


def _copied():
    """A keyed joint's Rotate keys on the clipboard, a cube picked to paste onto."""
    arm, pb = gj._source()
    gj.key_scope.copy_scope(bpy.context, gj.key_scope.KeyScope())
    bpy.ops.mesh.primitive_cube_add()
    gj._pick(bpy.context.object, bpy.context.object)
    bpy.context.scene.frame_set(1)
    return bpy.context.object


def _cb_copy(_s):
    gj.cb.set_selected_channels(["rx", "ry", "rz"])
    assert bpy.ops.allset.cb_clipboard(action="COPY") == {'FINISHED'}


def _cb_paste(_s):
    gj.cb.set_selected_channels(["rx", "ry", "rz"])
    assert bpy.ops.allset.cb_clipboard(action="PASTE") == {'FINISHED'}


def test_graph_joint_rotate_rows():
    rolls = {
        "Joint Tool": lambda _s: bpy.ops.allset.joint_tool(points='[[0, 5, 0], [2, 5, 0]]'),
        "Skeleton > Orient Joint": lambda s: gj.joints.orient(s, ["joint1"], "Z+", True, "yzx", True),
        "script joint": lambda _s: (cmds.select(clear=True), cmds.joint(p=(0, 0, 0)), cmds.joint(p=(0, 0, 2))),
    }
    copies = {
        "Key > Copy Keys": orr._menu("Key/Copy Keys"),
        "Edit > Keys > Copy Keys": orr._menu("Edit/Keys/Copy Keys"),
        "Channel Box Copy Selected": _cb_copy,
        "script cutKey": lambda _s: cmds.cutKey("joint2", at="rotateX"),
    }
    pastes = {
        "Key > Paste Keys": orr._menu("Key/Paste Keys"),
        "Edit > Keys > Paste Keys": orr._menu("Edit/Keys/Paste Keys"),
        "Time Slider Paste": lambda _s: bpy.ops.allset.time_keys(action="PASTE"),
        "Channel Box Paste Selected": _cb_paste,
    }
    orr.run_rows([
        ("Roll a new or oriented joint onto its axes", "operators.joint_frames.fit_roll", _chain, rolls),
        ("Copy a curve onto the animation clipboard by channel", "ui.cb_nodes.curve_channel", _keyed, copies),
        ("Paste a clipboard channel onto its curve", "operators.key_scope.clip_curve", _copied, pastes),
    ])
    gj._clean()

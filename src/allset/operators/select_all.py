# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya Select > All, Select > Inverse and Select > Deselect All in object mode: one function each, called by the
Select menu, the keys (Ctrl+Shift+A, Ctrl+Shift+I, Alt+D), the marking menus and the Tool Settings buttons
(``allset.select_all`` / ``allset.select_none``). In component mode the Select menu and the keys swap the
components (Blender's mesh select all).

- Select All: the visible objects, in creation order (the kit Outliner's numbers), the last created the lead; the
  hidden objects and the nodes picked by name (polyCube1, ffd1) leave the selection. Skeletons whose root joint is
  hidden are left out.
- Inverse: the visible objects swap selected / not selected; the hidden objects picked stay picked, and so do the
  nodes picked by name (ahead of the objects); the objects that join come in creation order after the hidden ones,
  the last one the lead. With only nodes or hidden objects picked the selection empties; with nothing picked
  nothing changes and Maya's error is returned.
- Deselect All: nothing picked (objects, joints, nodes), back to object mode.
"""

import bpy

INVERT_ERROR = "No dag objects or components selected to invert."


def _creation_ordered(context, objects):
    from ..ui import outliner_order
    rank = {ob: n for ob, n in outliner_order.numbers(list(context.scene.objects))}
    return sorted(objects, key=lambda ob: rank.get(ob, 0))


def _lead_last(context, objects):
    """Make ``objects`` the selection in this order, the last one the lead (Maya's selection list)."""
    from . import dag, pick_order
    dag.set_picked(context, objects)
    pick_order.set_order(context, objects)


def select_all(context):
    """Maya Select > All. Returns the Blender operator result."""
    from . import dag
    from .visibility import drop_hidden_skeletons
    dag.drop_hidden_picks(context)
    result = bpy.ops.object.select_all(action='SELECT')
    if 'FINISHED' in result:
        drop_hidden_skeletons(context)
        _lead_last(context, _creation_ordered(context, context.view_layer.objects.selected))
    return result


def invert_selection(context):
    """Maya Select > Inverse. Returns None, or Maya's error text when nothing is picked (nothing changes)."""
    from ..ui import cb_nodes
    from . import dag
    from .visibility import drop_hidden_skeletons
    nodes = cb_nodes.picked_nodes(context)
    objects = [ob for ob in dag.picked(context) if ob is not None]
    if not objects and not nodes:
        return INVERT_ERROR
    hidden = [ob for ob in dag.hidden_picks(context) if not ob.visible_get()]
    if not [ob for ob in objects if ob not in hidden]:
        # only nodes (polyCube1, ffd1) or only hidden objects picked: the selection empties
        dag.drop_hidden_picks(context)
        dag.set_picked(context, [])
        return None
    before = set(context.view_layer.objects.selected)
    dag.drop_hidden_picks(context)
    bpy.ops.object.select_all(action='INVERT')
    drop_hidden_skeletons(context)
    now = [ob for ob in context.view_layer.objects.selected if ob not in before]
    _lead_last(context, hidden + _creation_ordered(context, now))   # the hidden picks stay, ahead
    if nodes:
        cb_nodes.set_picked_nodes(nodes, first=True, context=context)
    return None


def deselect_all(context):
    """Maya Select > Deselect All: nothing picked, back to object mode."""
    from . import dag, joint_selection
    dag.drop_hidden_picks(context)
    joint_selection.clear(context)
    if context.mode == 'EDIT_MESH':
        bpy.ops.mesh.select_all(action='DESELECT')
    if context.mode != 'OBJECT' and context.active_object is not None:
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in context.view_layer.objects:
        ob.select_set(False)
    context.view_layer.objects.active = None

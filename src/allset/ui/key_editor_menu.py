# SPDX-License-Identifier: GPL-3.0-or-later
"""The right mouse button menu of the Graph Editor's and the Dope Sheet's key area: a plain list (not a marking
menu), opened on the press, like Maya. Its entries are those of the editor's Maya menu bar (same paths, so the same
commands, option boxes, labels and lock rules); the Graph Editor's Insert Key keys the selected curves at the frame
that was clicked. Outside the key area, and in the editors' other modes, the press goes on to Blender.
"""

import bpy
from bpy.props import IntProperty

from .. import i18n
from . import menu_sets, menu_tree
from .editor_kinds import DS, GE, enabled, is_dope, is_graph

INSERT = "insert"         # the Graph Editor's Insert Key (at the clicked frame)

# (label, entries) of a submenu that is part of a menu bar menu; entries are menu paths, "-" or INSERT
_GE_TANGENTS = ("Tangents", [f"{GE}/Tangents/{n}" for n in (
    "Auto", "Spline", "Linear", "Clamped", "Stepped", "Stepped Next", "Flat", "Fixed", "Plateau")] + ["-"]
    + [f"{GE}/Tangents/{n}" for n in ("In Tangent", "Out Tangent")] + ["-"]
    + [f"{GE}/Tangents/{n}" for n in ("Default In Tangent", "Default Out Tangent")] + ["-"]
    + [f"{GE}/Tangents/{n}" for n in ("Lock Tangent Length", "Free Tangent Length")])
_DS_EDIT = ("Edit", [f"{DS}/Edit/Scale", f"{DS}/Edit/Transformation Tools"])

MENUS = {
    GE: [INSERT, f"{GE}/Curves/Isolate Curve", "-", _GE_TANGENTS, f"{GE}/Tangents/Break Tangents",
         f"{GE}/Tangents/Unify Tangents", "-", f"{GE}/Curves/Non-weighted Tangents", f"{GE}/Curves/Weighted Tangents",
         "-", (i18n.mark("Snap Buffer"), f"{GE}/Curves/Buffer Curve/Snapshot"),
         (i18n.mark("Swap Buffer"), f"{GE}/Curves/Swap Buffer Curve")],
    DS: [f"{DS}/Edit/Undo", f"{DS}/Edit/Redo", "-"]
        + [f"{DS}/Edit/{n}" for n in ("Cut", "Copy", "Paste", "Delete", "Snap", "Select Unsnapped")]
        + ["-", _DS_EDIT, f"{DS}/View", "-", f"{DS}/Channels", f"{DS}/Keys"],
}

_CLICK = {"frame": 0}        # the frame under the press that opened the Graph Editor menu


def _node(path):
    """The menu data item of ``path`` (a menu bar menu: its title and items)."""
    editor, rest = path.split("/", 1)
    title = rest.split("/", 1)[0]
    for t, items in dict(_bars())[editor]:
        if t != title:
            continue
        if t == rest:
            return (t, items)
        for p, it in menu_tree.iter_items(items, f"{editor}/{t}"):
            if p == path:
                return it
    raise KeyError(path)


def _bars():
    from . import editor_menu_data
    return editor_menu_data.EDITORS.items()


def _top_menu(path):
    """Menu class of a menu bar menu ("Dope Sheet/View"), or None."""
    editor, rest = path.split("/", 1)
    if "/" in rest:
        return None
    titles = [title for title, _items in dict(_bars())[editor]]
    return menu_tree.editor_menu_idname(editor, titles.index(rest)) if rest in titles else None


def _draw(layout, entries, sub_ids):
    rows = []
    for entry in entries:
        if entry == "-":
            rows.append((None, ("-", "")))
        elif entry == INSERT:
            rows.append((INSERT, None))
        elif isinstance(entry, tuple) and isinstance(entry[1], list):
            rows.append(("submenu", entry))
        elif isinstance(entry, tuple):                       # (label shown here, path)
            rows.append((entry[1], (entry[0],)))
        else:
            rows.append((entry, None))
    for path, it in rows:
        if path == INSERT:
            op = layout.operator("allset.graph_insert_key_at", text="Insert Key")
            op.frame = _CLICK["frame"]
        elif path == "submenu":
            layout.menu(sub_ids[it[0]], text=it[0])
        elif path is None:
            layout.separator()
        elif _top_menu(path):
            layout.menu(_top_menu(path), text=path.rsplit("/", 1)[1])
        else:
            node = _node(path)
            label = i18n.iface(it[0] if it else node[0])
            menu_sets.draw_rows(layout, [(path, (label,) + tuple(node[1:]))], menu_sets.SUBMENU_IDS)


def _menu_class(idname, label, entries, sub_ids):
    def draw(self, context):
        _draw(self.layout, entries, sub_ids)
    return type(idname, (bpy.types.Menu,), {"bl_idname": idname, "bl_label": label, "draw": draw,
                                             "__doc__": f"Maya {label or 'key area'} menu"})


def _classes():
    out = []
    for editor, entries in MENUS.items():
        key = "".join(ch for ch in editor if ch.isalnum()).lower()
        sub_ids = {}
        for entry in entries:
            if isinstance(entry, tuple) and isinstance(entry[1], list):
                sub_ids[entry[0]] = f"ALLSET_MT_rmb_{key}_{len(sub_ids)}"
                out.append(_menu_class(sub_ids[entry[0]], entry[0], entry[1], {}))
        out.append(_menu_class(f"ALLSET_MT_rmb_{key}", "", entries, sub_ids))     # Maya's list has no title
    return out


_MENU_CLASSES = _classes()
MENU_IDS = {GE: "ALLSET_MT_rmb_grapheditor", DS: "ALLSET_MT_rmb_dopesheet"}


def all_paths():
    """Every menu path the two menus draw (tests check they exist)."""
    out = []
    for entries in MENUS.values():
        for entry in entries:
            if isinstance(entry, tuple) and isinstance(entry[1], list):
                out += [e for e in entry[1] if e != "-"]
            elif isinstance(entry, tuple):
                out.append(entry[1])
            elif entry not in ("-", INSERT):
                out.append(entry)
    return out


def _editor(context):
    space = getattr(context, "space_data", None)
    region = getattr(context, "region", None)
    if region is None or region.type != 'WINDOW' or not enabled(context):
        return None
    if is_graph(space):
        return GE
    if is_dope(space):
        return DS
    return None


class ALLSET_OT_key_editor_menu(bpy.types.Operator):
    """The key area's menu (Maya right mouse button in the Graph Editor and the Dope Sheet)"""
    bl_idname = "allset.key_editor_menu"
    bl_label = "Key Editor Menu"
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        editor = _editor(context)
        if editor is None:
            return {'PASS_THROUGH'}
        if editor == GE:
            region = context.region
            x, _y = region.view2d.region_to_view(event.mouse_x - region.x, event.mouse_y - region.y)
            from ..operators import graph_keys
            _CLICK["frame"] = graph_keys.insert_frame(x)
        bpy.ops.wm.call_menu(name=MENU_IDS[editor])
        return {'FINISHED'}


class ALLSET_OT_graph_insert_key_at(bpy.types.Operator):
    """Insert a key on the selected curves at the clicked frame, keeping the curve's shape"""
    bl_idname = "allset.graph_insert_key_at"
    bl_label = "Insert Key"
    bl_options = {'REGISTER', 'UNDO'}

    frame: IntProperty(name="Frame", options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return is_graph(getattr(context, "space_data", None))

    def execute(self, context):
        from ..operators import graph_keys
        curves = graph_keys.insert_curves(list(getattr(context, "visible_fcurves", None) or ()))
        if not graph_keys.insert_on(curves, self.frame):
            self.report({'WARNING'}, "Select a curve to insert a key on")
            return {'CANCELLED'}
        graph_keys.remember_selection(context.scene)        # Maya: inserting doesn't move the time
        return {'FINISHED'}


classes = (*_MENU_CLASSES, ALLSET_OT_key_editor_menu, ALLSET_OT_graph_insert_key_at)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

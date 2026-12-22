"""Maya Hide / Show of mesh components (one owner for Ctrl+H, Alt+H, Shift+H, Ctrl+Shift+H and the Display > Hide /
Show menu items in component mode, through ``allset.visibility``).

Like Maya: Hide Selection hides the picked components of the current kind (faces in face mode, ...) and they count as
still picked; Show Selection (Shift+H) shows the hidden components that are picked; Show Last Hidden (Ctrl+Shift+H)
shows the last hidden batch only; Hide Unselected (Alt+H) hides every unpicked one; Show All shows every component.
Blender can't keep a hidden component selected, so the kit remembers the picked hidden ones (``KEPT``) until the next
Hide or Show; each hide is a batch (``BATCHES``) on the mesh object."""

import bmesh
import bpy

BATCHES = "allset_hidden_batches"     # object ID property: [[kind, index, ...], ...], the last hide last
KEPT = "allset_hidden_picked"         # object ID property: [kind, index, ...], hidden components still picked
_KINDS = ("verts", "edges", "faces")


def _kind(context):
    mode = context.tool_settings.mesh_select_mode
    return 2 if mode[2] else 1 if mode[1] else 0


def _elements(bm, kind):
    seq = getattr(bm, _KINDS[kind])
    seq.ensure_lookup_table()
    return seq


def _edit(context):
    for ob in context.objects_in_mode_unique_data:
        if ob.type == 'MESH':
            bm = bmesh.from_edit_mesh(ob.data)
            yield ob, bm


def _done(ob):
    bmesh.update_edit_mesh(ob.data, loop_triangles=False, destructive=False)


def _batches(ob):
    return [list(b) for b in ob.get(BATCHES, [])]


def _show(ob, bm, items, select):
    """Unhide ``items`` ([kind, index, ...]); ``select``: pick them too (Maya keeps them picked)."""
    if not items:
        return 0
    seq = _elements(bm, items[0])
    n = 0
    for i in items[1:]:
        if i < len(seq) and seq[i].hide:
            seq[i].hide_set(False)
            if select:
                seq[i].select_set(True)
            n += 1
    return n


def hide(context, unselected=False):
    """Hide Selection (Ctrl+H) / Hide Unselected (Alt+H): the components of the current kind. Returns the count."""
    kind = _kind(context)
    total = 0
    for ob, bm in _edit(context):
        seq = _elements(bm, kind)
        picked = [e.index for e in seq if not e.hide and e.select != unselected]
        if not picked:
            continue
        for i in picked:
            seq[i].hide_set(True)
        ob[BATCHES] = _batches(ob) + [[kind] + picked]
        ob[KEPT] = [] if unselected else [kind] + picked
        bm.select_flush_mode()
        _done(ob)
        total += len(picked)
    return total


def show_selected(context):
    """Show Selection (Shift+H): the hidden components that are still picked come back, picked."""
    total = 0
    for ob, bm in _edit(context):
        kept = list(ob.get(KEPT, []))
        total += _show(ob, bm, kept, True)
        ob[KEPT] = []
        _done(ob)
    return total


def show_last(context):
    """Show Last Hidden (Ctrl+Shift+H): the last hidden batch only; those still picked come back picked."""
    total = 0
    for ob, bm in _edit(context):
        batches = _batches(ob)
        if not batches:
            continue
        last = batches.pop()
        kept = set(ob.get(KEPT, [])[1:]) if list(ob.get(KEPT, []))[:1] == last[:1] else set()
        seq = _elements(bm, last[0])
        for i in last[1:]:
            if i < len(seq) and seq[i].hide:
                seq[i].hide_set(False)
                if i in kept:
                    seq[i].select_set(True)
                total += 1
        ob[BATCHES] = batches
        ob[KEPT] = []
        _done(ob)
    return total


def show_all(context):
    """Show All (Display > Show > All / All Components): every hidden component; the picks stay."""
    total = 0
    for ob, bm in _edit(context):
        for kind in range(3):
            for e in _elements(bm, kind):
                if e.hide:
                    e.hide_set(False)
                    total += 1
        ob[BATCHES] = []
        ob[KEPT] = []
        _done(ob)
    return total


def forget(meshes_objects):
    """Drop the remembered batches (an object-mode Show All Components revealed everything)."""
    for ob in meshes_objects:
        for key in (BATCHES, KEPT):
            if key in ob:
                del ob[key]


def apply(context, action):
    """``allset.visibility``'s action in mesh component mode. Returns the count changed."""
    if action in ('HIDE', 'TOGGLE'):
        return hide(context)
    if action == 'HIDE_UNSELECTED':
        return hide(context, unselected=True)
    if action == 'SHOW_SELECTED':
        return show_selected(context)
    if action == 'SHOW_LAST':
        return show_last(context)
    if action == 'SHOW_ALL':
        return show_all(context)
    return 0

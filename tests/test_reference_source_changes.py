"""References follow their source file (#744).

#744 (Maya: opening a scene shows the referenced file as it is saved now; Reload Reference brings in what was saved
while the scene is open; the scene's edits on the reference stay): a rig file changed after it was referenced
(a mesh point moved, a skin weight changed, a joint added, a locator added at the top and one in a sub-collection,
a locator deleted) shows the change after the scene is opened again and after Reload, the new nodes editable and
named ``ns:name``, the moved control kept where the scene put it; a second reference of the file gets its own copies.
"""

import os
import shutil
from importlib import import_module
from pathlib import Path

import bpy

import kit

refs = import_module(kit.MODULE + ".operators.references")

TMP = Path(__file__).resolve().parents[1] / "tmp" / os.environ.get("ALLSET_SANDBOX", "test_env") / "ref_src_changes"
RIG, V1, V2, SHOT = TMP / "rig.blend", TMP / "rig_v1.blend", TMP / "rig_v2.blend", TMP / "shot.blend"


def _source(path, changed=False):
    """A rig: ``skel`` (root > spine > head, keyed in the file), ``body`` bound to it in collection ``geo``, ``ctrl``
    driving ``head`` by a constraint, ``oldLoc``. Changed: body's top point higher and its spine weight 0.9, a ``tip``
    joint, ``extraLoc`` at the top, ``geoLoc`` in ``geo``, no ``oldLoc``."""
    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    geo = bpy.data.collections.new("geo")
    scene.collection.children.link(geo)
    arm = bpy.data.objects.new("skel", bpy.data.armatures.new("skel"))
    scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    prev = None
    for i, n in enumerate(["root", "spine", "head"] + (["tip"] if changed else [])):
        b = arm.data.edit_bones.new(n)
        b.head, b.tail = (0, 0, i), (0, 0, i + 1)
        if prev is not None:
            b.parent, b.use_connect = prev, True
        prev = b
    bpy.ops.object.mode_set(mode='OBJECT')
    for pb in arm.pose.bones:
        pb.rotation_mode = 'XYZ'
    arm.pose.bones["root"].keyframe_insert("rotation_euler", frame=1)      # the file animates the skeleton
    me = bpy.data.meshes.new("body")
    me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 3 if changed else 2)], [], [(0, 1, 2)])
    body = bpy.data.objects.new("body", me)
    geo.objects.link(body)
    for n in ("root", "spine", "head"):
        body.vertex_groups.new(name=n).add([0, 1, 2], (0.9 if changed else 0.5) if n == "spine" else 0.25, 'REPLACE')
    body.modifiers.new("Armature", 'ARMATURE').object = arm
    ctrl = bpy.data.objects.new("ctrl", None)
    scene.collection.objects.link(ctrl)
    arm.pose.bones["head"].constraints.new('COPY_ROTATION').target = ctrl
    if changed:
        scene.collection.objects.link(bpy.data.objects.new("extraLoc", None))
        geo.objects.link(bpy.data.objects.new("geoLoc", None))
    else:
        scene.collection.objects.link(bpy.data.objects.new("oldLoc", None))
    bpy.ops.wm.save_as_mainfile(filepath=str(path))


def _sources():
    TMP.mkdir(parents=True, exist_ok=True)
    _source(V2, changed=True)
    _source(V1)
    shutil.copy(V1, RIG)


def _reference(ns="rig"):
    assert bpy.ops.allset.create_reference(filepath=str(RIG), namespace=ns) == {'FINISHED'}
    return refs.find(ns)


def _check_changed(ns="rig"):
    obs = bpy.data.objects
    shown = {o.name for o in bpy.context.scene.objects}
    for name in ("skel", "body", "ctrl", "extraLoc", "geoLoc"):
        ob = obs.get(f"{ns}:{name}")
        assert ob is not None and ob.name in shown, (ns, name, sorted(shown))
        assert ob.library is None and ob.override_library is not None, (name, "editable like the others")
    assert f"{ns}:oldLoc" not in obs, "deleted in the source"
    assert not [o.name for o in bpy.context.scene.objects if o.library is not None], "nothing linked left in view"
    assert [c.name for c in obs[f"{ns}:geoLoc"].users_collection] == [f"{ns}:geo"], [c.name for c in obs[f"{ns}:geoLoc"].users_collection]
    assert [c.name for c in obs[f"{ns}:extraLoc"].users_collection] == [ns]
    body, skel = obs[f"{ns}:body"], obs[f"{ns}:skel"]
    assert abs(body.data.vertices[2].co.z - 3.0) < 1e-6, tuple(body.data.vertices[2].co)
    spine = body.vertex_groups["spine"].index
    assert abs(next(g.weight for g in body.data.vertices[0].groups if g.group == spine) - 0.9) < 1e-6
    assert [b.name for b in skel.pose.bones] == ["root", "spine", "head", "tip"]
    assert [m.object for m in body.modifiers if m.type == 'ARMATURE'] == [skel]
    assert skel.pose.bones["head"].constraints[0].target == obs[f"{ns}:ctrl"]


def test_opening_the_scene_shows_the_saved_source():
    _sources()
    bpy.ops.wm.read_homefile(use_empty=True)
    _reference()
    _reference()                # a second reference of the same file: rig1
    bpy.data.objects["rig:ctrl"].location = (0, 0, 5)       # reference edits
    bpy.data.objects["rig1:body"].location = (2, 0, 0)      # on a node in a collection that gets a new member
    bpy.ops.wm.save_as_mainfile(filepath=str(SHOT))
    shutil.copy(V2, RIG)
    bpy.ops.wm.open_mainfile(filepath=str(SHOT))
    _check_changed("rig")
    _check_changed("rig1")
    assert tuple(bpy.data.objects["rig:ctrl"].location) == (0, 0, 5), "the scene's edit stays"
    assert tuple(bpy.data.objects["rig1:ctrl"].location) == (0, 0, 0)
    assert tuple(bpy.data.objects["rig1:body"].location) == (2, 0, 0)
    assert tuple(bpy.data.objects["rig:body"].location) == (0, 0, 0)
    # saved and opened again: the same, nothing doubled
    names = sorted(o.name for o in bpy.data.objects if o.library is None)
    bpy.ops.wm.save_mainfile()
    bpy.ops.wm.open_mainfile(filepath=str(SHOT))
    assert sorted(o.name for o in bpy.data.objects if o.library is None) == names
    _check_changed("rig")


def test_reload_brings_in_changes_saved_while_open():
    _sources()
    bpy.ops.wm.read_homefile(use_empty=True)
    ref = _reference()
    bpy.data.objects["rig:ctrl"].location = (0, 0, 5)
    bpy.context.window_manager.allset_ref_current = ref.name
    shutil.copy(V2, RIG)                # the source saved while this scene is open
    assert bpy.ops.allset.reference_cmd(action="RELOAD", reference=ref.name) == {'FINISHED'}
    _check_changed("rig")
    assert tuple(bpy.data.objects["rig:ctrl"].location) == (0, 0, 5)

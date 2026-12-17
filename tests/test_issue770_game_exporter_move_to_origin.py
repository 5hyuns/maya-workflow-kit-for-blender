"""Issue #770: Game Exporter Move to Origin. While a file is written, the pivot of the top of each exported hierarchy
sits at the world origin (rotation and scale stay); a location axis with keys keeps its keys; the scene is put back
afterwards. Each file of Multiple Files has its own root at the origin."""

import math
import os
from importlib import import_module

import bpy
from mathutils import Vector

import kit

ge = import_module(kit.MODULE + ".operators.game_exporter")
file_io = import_module(kit.MODULE + ".operators.file_io")

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tmp", "test_issue770")


def _scene():
    if bpy.context.object is not None and bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end, sc.frame_current = 1, 20, 1
    a = bpy.data.objects.new("a", bpy.data.meshes.new("a"))
    a.location = (3.0, 1.0, 2.0)
    grp = bpy.data.objects.new("grp", None)
    grp.location, grp.rotation_euler = (-4.0, 1.0, 3.0), (0.0, 0.0, math.radians(30))
    c = bpy.data.objects.new("c", bpy.data.meshes.new("c"))
    for ob in (a, grp, c):
        sc.collection.objects.link(ob)
    c.parent = grp
    c.location = (1.0, 0.5, 0.0)
    bpy.context.view_layer.update()
    s = sc.allset_game_exporter
    s.clips.clear()
    os.makedirs(OUT, exist_ok=True)
    s.export_type, s.export_set, s.model_file_mode = 'MODEL', 'ALL', 'SINGLE'
    s.export_path, s.export_filename, s.move_to_origin = OUT, "m", True
    return sc, s


class _Record:
    """Each file's world positions (and the location of ``a``) at the moment it is written."""

    def __enter__(self):
        self.files = []
        self.orig = file_io.write

        def write(context, fmt, path, *args, **kw):
            self.files.append((os.path.basename(path), {
                ob.name: (Vector(ob.matrix_world.translation), tuple(ob.location))
                for ob in context.scene.objects}))
            return self.orig(context, fmt, path, *args, **kw)
        file_io.write = write
        return self

    def __exit__(self, *exc):
        file_io.write = self.orig


def _close(v, want):
    return (Vector(v) - Vector(want)).length < 1e-5


def _c_under_grp_at_origin():
    rz = math.radians(30)
    return (math.cos(rz) * 1.0 - math.sin(rz) * 0.5, math.sin(rz) * 1.0 + math.cos(rz) * 0.5, 0.0)


def test_single_file_moves_each_root_pivot_to_the_origin_and_puts_the_scene_back():
    sc, s = _scene()
    with _Record() as rec:
        ge.export(bpy.context, s)
    assert [f for f, _w in rec.files] == ["m.fbx"]
    w = rec.files[0][1]
    assert _close(w["a"][0], (0, 0, 0)), w["a"]
    assert _close(w["grp"][0], (0, 0, 0)), w["grp"]
    assert _close(w["c"][0], _c_under_grp_at_origin()), w["c"]       # the child keeps its place under grp
    ob = bpy.data.objects
    assert _close(ob["a"].location, (3, 1, 2)) and _close(ob["grp"].location, (-4, 1, 3))
    assert abs(ob["grp"].rotation_euler.z - math.radians(30)) < 1e-6
    assert _close(ob["c"].location, (1, 0.5, 0))


def test_off_writes_the_scene_where_it_is():
    sc, s = _scene()
    s.move_to_origin = False
    with _Record() as rec:
        ge.export(bpy.context, s)
    w = rec.files[0][1]
    assert _close(w["a"][0], (3, 1, 2)) and _close(w["grp"][0], (-4, 1, 3)), w


def test_multiple_files_each_root_at_the_origin():
    sc, s = _scene()
    s.model_file_mode, s.export_filename = 'PER_ROOT', "m_"
    with _Record() as rec:
        ge.export(bpy.context, s)
    files = dict(rec.files)
    assert sorted(files) == ["m_a.fbx", "m_grp.fbx"], sorted(files)
    assert _close(files["m_a.fbx"]["a"][0], (0, 0, 0))
    assert _close(files["m_grp.fbx"]["grp"][0], (0, 0, 0))


def test_selected_child_moves_by_the_top_of_its_hierarchy():
    sc, s = _scene()
    s.export_set = 'SELECTION'
    for ob in bpy.data.objects:
        ob.select_set(ob.name == "c")
    with _Record() as rec:
        ge.export(bpy.context, s)
    w = rec.files[0][1]
    assert _close(w["c"][0], _c_under_grp_at_origin()), w["c"]
    assert _close(w["grp"][0], (-4, 1, 3)), "an object left out of the file is not moved"


def test_keyed_location_axes_keep_their_keys():
    sc, s = _scene()
    a = bpy.data.objects["a"]
    for f, x in ((1, 3.0), (20, 9.0)):
        a.location.x = x
        a.keyframe_insert("location", index=0, frame=f)
    sc.frame_set(1)
    s.export_type, s.export_filename, s.file_split = 'ANIMATION', "anim", 'SINGLE'
    clip = s.clips.add()
    clip.name, clip.start, clip.end, clip.export = "walk", 1.0, 20.0, True
    with _Record() as rec:
        ge.export(bpy.context, s)
    loc = rec.files[0][1]["a"][1]
    assert abs(loc[0] - 3.0) < 1e-5 and abs(loc[1]) < 1e-5 and abs(loc[2]) < 1e-5, loc
    assert _close(a.location, (3, 1, 2))


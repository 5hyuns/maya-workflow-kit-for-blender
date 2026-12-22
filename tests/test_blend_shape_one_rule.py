"""Blend Shape, one owner (operators/blend_targets) for Deform > Blend Shape, the Shape Editor's Create Blend Shape /
Add Selection as Target and the script command blendShape: Check topology compares the point count only (another
face layout with the same count is accepted; another count is refused while it is on, accepted while it is off), the
base alone gets an empty blendShape1, the Deform menu names a target after its transform and Add Selection after
its shape (a taken name gets the next number), and the same mesh may be added twice."""
import contextlib
import io
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
dag = import_module(kit.MODULE + ".operators.dag")

CUBE = [(x, y, z) for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)]
FACES = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]


def _mesh(name, verts, faces):
    me = bpy.data.meshes.new(name[:-1] + "Shape" + name[-1])
    me.from_pydata(verts, [], faces)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _plane(name, sx, sy):
    """A plane of sx x sy quads in XY (sx 3 sy 1 = 8 points 3 faces, like the cube's 8 points 6 faces)."""
    verts = [(i / sx - 0.5, j / sy - 0.5, 0.25) for j in range(sy + 1) for i in range(sx + 1)]
    faces = [(j * (sx + 1) + i, j * (sx + 1) + i + 1, (j + 1) * (sx + 1) + i + 1, (j + 1) * (sx + 1) + i)
             for j in range(sy) for i in range(sx)]
    return _mesh(name, verts, faces)


def _scene(sx=3, sy=1):
    """pCube1 (8 points) and pPlane1 (sx x sy quads)."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.wm.read_homefile(use_empty=True)       # no shape keys left from the last scene
    wm = bpy.context.window_manager
    wm.allset_se_current = wm.allset_se_edit = ""
    return _mesh("pCube1", CUBE, FACES), _plane("pPlane1", sx, sy)


def _pick(*obs):
    dag.set_picked(bpy.context, list(obs))
    for o in bpy.context.scene.objects:
        o.select_set(o in obs)
    bpy.context.view_layer.objects.active = obs[-1]


def _targets(ob):
    key = ob.data.shape_keys
    return None if key is None else [kb.name for kb in key.key_blocks[1:]]


def _deform_menu(check):
    def run(cube, plane):
        _pick(plane, cube)
        try:
            return bpy.ops.allset.blend_shape(check_topology=check)
        except RuntimeError as ex:
            return str(ex)
    return run


def _script(check):
    def run(cube, plane):
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                return cmds.blendShape("pPlane1", "pCube1", tc=check)
        except RuntimeError as ex:
            return out.getvalue() + str(ex)
    return run


def _add_selection(check):
    def run(cube, plane):
        _pick(cube)
        assert bpy.ops.allset.shape_create() == {'FINISHED'}
        bpy.context.window_manager.allset_se_current = cube.data.shape_keys.name
        _pick(plane, cube)
        try:
            return bpy.ops.allset.shape_add_selection(check_topology=check)
        except RuntimeError as ex:
            return str(ex)
    return run


ENTRIES = {"Deform > Blend Shape": _deform_menu, "script blendShape": _script,
           "Shape Editor Add Selection as Target": _add_selection}
MISMATCH = "Target pPlaneShape1 does not match with base pCubeShape1."


def test_same_point_count_other_faces_is_accepted():
    for check in (True, False):
        for name, entry in ENTRIES.items():
            cube, plane = _scene(3, 1)
            res = entry(check)(cube, plane)
            assert not isinstance(res, str), (name, check, res)
            assert len(_targets(cube)) == 1, (name, check, _targets(cube))
            kb = cube.data.shape_keys.key_blocks[1]
            assert kb.value == 0.0
            assert [tuple(round(c, 4) for c in p.co) for p in kb.data] == \
                [tuple(round(c, 4) for c in v.co) for v in plane.data.vertices], name


def test_other_point_count_is_refused_with_check_on():
    for name, entry in ENTRIES.items():
        cube, plane = _scene(3, 2)
        res = entry(True)(cube, plane)
        assert isinstance(res, str) and MISMATCH in res, (name, res)
        if name != "Shape Editor Add Selection as Target":
            assert "No deformable objects selected." in res, (name, res)
            assert cube.data.shape_keys is None, (name, "a node was made")
        else:
            assert _targets(cube) == [], (name, _targets(cube))


def test_other_point_count_is_accepted_with_check_off():
    for name, entry in ENTRIES.items():
        cube, plane = _scene(3, 2)
        res = entry(False)(cube, plane)
        assert not isinstance(res, str), (name, res)
        assert len(_targets(cube)) == 1, (name, _targets(cube))


def test_base_alone_gets_an_empty_node():
    for name, run in (("Deform > Blend Shape", lambda: bpy.ops.allset.blend_shape()),
                      ("script blendShape", lambda: cmds.blendShape("pCube1")),
                      ("Shape Editor Create Blend Shape", lambda: bpy.ops.allset.shape_create())):
        cube, _plane_ob = _scene()
        _pick(cube)
        res = run()
        assert res in ({'FINISHED'}, ["blendShape1"]), (name, res)
        assert cube.data.shape_keys.name == "blendShape1" and _targets(cube) == [], name


def test_target_names():
    cube, plane = _scene()
    _deform_menu(True)(cube, plane)
    assert _targets(cube) == ["pPlane1"]          # the Deform menu: the transform's name
    cube, plane = _scene()
    _add_selection(True)(cube, plane)
    assert _targets(cube) == ["pPlaneShape1"]     # Add Selection: the shape's name
    # a taken name gets the next number; the same mesh again is another target
    cube, _p = _scene()
    other = _mesh("pCube2", CUBE, FACES)
    _pick(cube)
    bpy.ops.allset.shape_create()
    bpy.context.window_manager.allset_se_current = cube.data.shape_keys.name
    for _i in range(2):
        _pick(other, cube)
        assert bpy.ops.allset.shape_add_selection() == {'FINISHED'}
    assert _targets(cube) == ["pCubeShape2", "pCubeShape3"], _targets(cube)


def test_script_edit_adds_a_target_named_after_the_transform():
    cube, _p = _scene()
    other = _mesh("pCube2", CUBE, FACES)
    _pick(cube)
    cmds.blendShape("pCube1")
    cmds.blendShape(cube.data.shape_keys.name, e=True, t=("pCube1", 9, "pCube2", 1.0))
    assert _targets(cube) == ["pCube2"], _targets(cube)
    assert other.name in bpy.data.objects

"""A playback start or end set outside the animation range widens the animation range to it, like Maya, whichever
entry sets it: the Range Slider's playback fields, Set Range to >
Min/Max and framing a Time Slider bookmark. The script command playbackOptions -min / -max leaves the animation
range as it is, and -ast / -aet set it as given."""

from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
dag = import_module(kit.MODULE + ".operators.dag")
bookmarks = import_module(kit.MODULE + ".operators.bookmarks")


def _scene(keys=()):
    """Animation range 10 - 100, playback range 20 - 60; pCube1 with Translate X keys at ``keys``."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    sc = bpy.context.scene
    for m in list(sc.timeline_markers):
        sc.timeline_markers.remove(m)
    sc.frame_start, sc.frame_end = 10, 100
    sc.use_preview_range = True
    sc.frame_preview_start, sc.frame_preview_end = 20, 60
    if keys:
        bpy.ops.mesh.primitive_cube_add()
        ob = bpy.context.active_object
        ob.name = "pCube1"
        dag.set_picked(bpy.context, [ob])
        for f in keys:
            cmds.setKeyframe("pCube1", at="tx", t=f, v=float(f))
    sc.frame_set(30)
    return sc


def _ranges(sc):
    return (sc.frame_start, sc.frame_end), (sc.frame_preview_start, sc.frame_preview_end), sc.use_preview_range


def _compare(entries):
    got = {}
    for name, (keys, run) in entries.items():
        sc = _scene(keys)
        run(sc)
        got[name] = _ranges(sc)
    first = next(iter(got.values()))
    assert all(v == first for v in got.values()), got
    return first


def _bookmark(start, end):
    def run(sc):
        m = bookmarks.create(bpy.context, start=start, end=end)
        bookmarks.frame(sc, m)
    return run


def test_end_past_the_animation_end_widens_it():
    got = _compare({
        "Range Slider playback end field": ((), lambda sc: setattr(sc, "allset_playback_end", 150)),
        "Playback > Set Range to > Min/Max": ((20, 150), lambda _sc: bpy.ops.allset.menu_item(
            item="Playback/Set Range to/Min/Max")),
        "Time Slider bookmark framed": ((), _bookmark(20, 150)),
    })
    assert got == ((10, 150), (20, 150), True), got


def test_start_before_the_animation_start_widens_it():
    got = _compare({
        "Range Slider playback start field": ((), lambda sc: setattr(sc, "allset_playback_start", 3)),
    })
    assert got == ((3, 100), (3, 60), True), got


def test_script_playback_options_keeps_the_animation_range():
    sc = _scene()
    cmds.playbackOptions(max=150)
    assert _ranges(sc)[0] == (10, 100), _ranges(sc)
    sc = _scene()
    cmds.playbackOptions(min=90)
    assert _ranges(sc)[0] == (10, 100) and _ranges(sc)[1] == (90, 91), _ranges(sc)


def test_inside_the_animation_range_keeps_it():
    got = _compare({
        "Range Slider playback fields": ((), lambda sc: (setattr(sc, "allset_playback_start", 30),
                                                         setattr(sc, "allset_playback_end", 50))),
        "script playbackOptions -min -max": ((), lambda _sc: cmds.playbackOptions(min=30, max=50)),
    })
    assert got == ((10, 100), (30, 50), True), got


def test_animation_range_flags_stay_as_given():
    sc = _scene()
    cmds.playbackOptions(ast=40, aet=80)
    assert _ranges(sc) == ((40, 80), (20, 60), True), _ranges(sc)

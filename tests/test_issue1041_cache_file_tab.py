"""#1041: the Attribute Editor tab of a cache modifier (an imported Alembic / USD cache) has what Blender's own
modifier panel has for the file: the cache file with its path and a button that reads the file again, and Object
Path as a search over the objects in the file. The node's other attributes stay rows of the tab."""

import os
import shutil
import tempfile

import bpy

import kit

MOD = kit.MODULE


def _mod(name):
    from importlib import import_module
    return import_module(MOD + name)


def _empty():
    kit.maya_mode_on()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.data.batch_remove(list(bpy.data.cache_files) + list(bpy.data.meshes))


def _scene():
    """A cube with a cache modifier on an Alembic file of that cube; (object, modifier, cache file, file with a
    second object, the file the cache reads)."""
    _empty()
    folder = tempfile.mkdtemp(prefix="allset_1041_")
    one, two, work = (os.path.join(folder, n + ".abc") for n in ("one", "two", "work"))
    bpy.ops.mesh.primitive_cube_add()
    box = bpy.context.object
    box.name, box.data.name = "box", "boxShape"
    bpy.ops.wm.alembic_export(filepath=one)
    bpy.ops.mesh.primitive_uv_sphere_add()
    bpy.context.object.name, bpy.context.object.data.name = "ball", "ballShape"
    bpy.ops.wm.alembic_export(filepath=two)
    shutil.copyfile(one, work)
    assert bpy.ops.cachefile.open(filepath=work) == {'FINISHED'}
    cache = bpy.data.cache_files[-1]
    md = box.modifiers.new("MeshSequenceCache", 'MESH_SEQUENCE_CACHE')
    md.cache_file = cache
    md.object_path = "/box/boxShape"
    bpy.context.view_layer.update()
    return box, md, cache, two, work


def _draw(ob, md):
    """The layout calls the modifier's Attribute Editor tab makes: [(name, args, keywords)]."""
    log = []

    class _Lay:
        def panel(self, *a, **k):
            return self, self

        def __getattr__(self, name):
            def call(*a, **k):
                log.append((name, a, k))
                return self
            return call

    _mod(".ui.ae_rows").draw_history(_Lay(), bpy.context, ob, md)
    return log


def _props(log, owner):
    return [a[1] for name, a, _k in log if name == "prop" and a and a[0] == owner]


def test_tab_has_the_reload_button_and_the_object_path_search():
    ob, md, cache, _two, _work = _scene()
    assert [p.path for p in cache.object_paths] == ["/box/boxShape"]
    log = _draw(ob, md)
    assert any(name == "template_ID" and a[:2] == (md, "cache_file") and k.get("open") == "cachefile.open"
               for name, a, k in log), log
    assert "filepath" in _props(log, cache), log
    assert any(name == "operator" and a and a[0] == "cachefile.reload" for name, a, _k in log), log
    assert any(name == "context_pointer_set" and a == ("edit_cachefile", cache) for name, a, _k in log), log
    searches = [a for name, a, _k in log if name == "prop_search"]
    assert searches == [(md, "object_path", cache, "object_paths")], searches
    # the file and the path are drawn once, the node's other attributes as before
    mine = _props(log, md)
    assert "cache_file" not in mine and "object_path" not in mine, mine
    assert [p for p in mine if p != "show_viewport"] == ["read_data", "use_vertex_interpolation", "velocity_scale"], mine


def test_tab_without_a_file_offers_to_open_one():
    ob, md, _cache, _two, _work = _scene()
    md.cache_file = None
    log = _draw(ob, md)
    assert any(name == "template_ID" and a[:2] == (md, "cache_file") and k.get("open") == "cachefile.open"
               for name, a, k in log), log
    assert not any(name == "operator" and a and a[0] == "cachefile.reload" for name, a, _k in log), log
    assert not any(name == "prop_search" for name, _a, _k in log), log
    assert _props(log, md).count("object_path") == 1


def test_reload_button_lists_an_object_added_to_the_file():
    ob, md, cache, two, work = _scene()
    log = _draw(ob, md)
    name, pointer = next(a for n, a, _k in log if n == "context_pointer_set")
    shutil.copyfile(two, work)                 # the file gets a second object outside Blender
    assert [p.path for p in cache.object_paths] == ["/box/boxShape"]
    with bpy.context.temp_override(**{name: pointer}):
        assert bpy.ops.cachefile.reload() == {'FINISHED'}
    bpy.context.view_layer.update()
    assert sorted(p.path for p in cache.object_paths) == ["/ball/ballShape", "/box/boxShape"]
    assert md.object_path == "/box/boxShape"


def test_other_modifier_tabs_keep_their_rows():
    _empty()
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.object
    md = ob.modifiers.new("Displace", 'DISPLACE')
    log = _draw(ob, md)
    assert not any(name in {"template_ID", "prop_search"} for name, _a, _k in log), log
    assert "strength" in _props(log, md)

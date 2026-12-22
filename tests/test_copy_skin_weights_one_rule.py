"""Copy Skin Weights onto a mesh with no skin, one owner (skin_copy_mirror.copy_weights) for Skin > Copy Skin Weights,
its option window and the script command copySkinWeights: nothing is made (no skin, no weights), the menu says "No
skins selected to copy.", the script command fails with "Skipping '<shape>' since it is not a skinned object.";
onto a skinned mesh the weights are copied."""
from importlib import import_module

import bpy

import kit
from test_step140_rig import _bound, _cylinder, _run, _select, _w, ow

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
skin = import_module(kit.MODULE + ".operators.skin")
dag = import_module(kit.MODULE + ".operators.dag")


def _scene():
    """joint1 > joint2 > joint3 bound to a cylinder (its skin skinCluster1) and a second cylinder with no skin,
    source then destination picked."""
    arm, cyl = _bound()
    other = _cylinder()
    other.name = "pCylinder2"
    other.data.name = "pCylinderShape2"
    _select(cyl, other)
    dag.set_picked(bpy.context, [cyl, other])
    return arm, cyl, other


def _error(run):
    try:
        res = run()
    except RuntimeError as ex:
        return str(ex)
    return res if isinstance(res, str) else None


def _options_copy():
    """The Copy Skin Weights Options window's Copy button (its error comes back as text)."""
    return ow.run(_w("copy_skin_weights"), bpy.context, {})


ENTRIES = {
    "Skin > Copy Skin Weights": lambda s: _error(lambda: bpy.ops.allset.menu_item(item="Skin/Copy Skin Weights")),
    "Copy Skin Weights Options Copy": lambda s: _error(_options_copy),
    "script copySkinWeights -noMirror": lambda s: _error(lambda: cmds.copySkinWeights(noMirror=True)),
    "script copySkinWeights -ss": lambda s: _error(lambda: cmds.copySkinWeights(
        "pCylinder2", ss=skin.armature_modifier(s[1]).name, noMirror=True)),
}
MENU = "No skins selected to copy."
SCRIPT = "Skipping 'pCylinderShape2' since it is not a skinned object."


def test_nothing_is_made_on_a_mesh_with_no_skin():
    for name, entry in ENTRIES.items():
        s = _scene()
        err = entry(s)
        want = SCRIPT if name.startswith("script") else MENU
        assert err is not None and want in err, (name, err)
        other = s[2]
        assert skin.armature_modifier(other) is None, (name, "a skin was made")
        assert not other.vertex_groups, (name, [vg.name for vg in other.vertex_groups])


def test_destination_skin_flag_errors():
    s = _scene()
    assert _error(lambda: cmds.copySkinWeights(ss="skinCluster1", ds="pCylinder2", noMirror=True)) == \
        "A skinCluster node should be specified with the -destinationSkin/-ds flag."
    for ds in ("", "skinCluster9"):
        assert _error(lambda: cmds.copySkinWeights(ss="skinCluster1", ds=ds, noMirror=True)) == \
            "No matches to destination skin value.", ds
    assert skin.armature_modifier(s[2]) is None


def test_weights_copy_onto_a_skinned_mesh():
    for name, entry in ENTRIES.items():
        arm, cyl, other = _scene()
        _select(arm, other)
        _run("bind_skin_maya")
        for vg in other.vertex_groups:
            vg.remove([v.index for v in other.data.vertices])
        _select(cyl, other)
        dag.set_picked(bpy.context, [cyl, other])
        assert entry((arm, cyl, other)) is None, name
        top = max(other.data.vertices, key=lambda v: v.co.z)
        assert any(other.vertex_groups[g.group].name == "joint3" and g.weight > 0.3 for g in top.groups), name

"""UV > Cylindrical / Spherical from object mode are one rule, like Maya (the object selection becomes all its
faces): the main UV menu and the UV Editor's Create menu run the same projection, so they leave the same UVs, the
same projection node with its manipulator shown, and object mode."""
from importlib import import_module

import bpy

import kit
import test_issue748_proj_node as pn

extrude = import_module(kit.MODULE + ".operators.extrude")
uvp = import_module(kit.MODULE + ".operators.uv_projection")


def _result(ob):
    rec = extrude.RECORDS.get(ob.name)
    return (bpy.context.mode, [tuple(round(c, 4) for c in uv) for uv in pn._uvs(ob)],
            rec.spec.node if rec is not None else None,
            rec is not None and uvp.object_state_ok(ob, rec),
            extrude.SHOWN.get("ob"))


def test_main_menu_and_uv_editor_project_alike():
    for kind in ("Cylindrical", "Spherical"):
        seen = {}
        for path in (f"UV/{kind}", f"UV Editor/Create/{kind}"):
            ob = pn._box()
            extrude.SHOWN.clear()
            assert bpy.ops.allset.menu_item(item=path) == {'FINISHED'}, path
            seen[path] = _result(ob)
        values = list(seen.values())
        assert values[0] == values[1], (kind, seen)
        assert values[0][0] == 'OBJECT' and values[0][2] and values[0][3] and values[0][4] == "pCube1", (kind, seen)

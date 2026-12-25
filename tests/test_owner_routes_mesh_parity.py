"""Owner rows (see tests/test_owner_routes.py) for Mesh > Cleanup's "Fix by Tesselation" (its triangles come from
triangulate.triangulate_faces, the Mesh > Triangulate owner) and Edit Mesh > Flip / Symmetrize after the seam
pick (poly_symmetrize.flip / poly_symmetrize.symmetrize): the menu item, the Shift+right button marking menu, the
option box and the seam click."""
from importlib import import_module

import bpy

import kit
import test_mesh_parity_one_rule as mp
import test_owner_routes as orr

ow = import_module(kit.MODULE + ".operators.option_windows")


def _six():
    ob = mp._six_sided()
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    return ob


def _flip_cube():
    ob = mp._flip_cube()
    mp._pick(ob, 'VERT', verts=[0, 3, 6, 9])
    return ob


def _seam(op):
    def run(_state):
        ob = bpy.context.object
        seam = next(e.index for e in ob.data.edges if set(e.vertices) == set(mp.SEAM))
        orr._ok(getattr(bpy.ops.allset, op)(object_name=ob.name, edge=seam))
    return run


def test_mesh_parity_rows():
    old = ow.saved("poly_cleanup")
    try:
        ow.store("poly_cleanup", {**ow.current("poly_cleanup"), "nsided": True})
        orr.run_rows([
            ("Cleanup tessellates faces", "operators.triangulate.triangulate_faces", _six, {
                "Mesh > Cleanup...": orr._menu("Mesh/Cleanup..."),
                "Mesh > Cleanup... option box": lambda _s: ow.run(ow.find_path("Mesh/Cleanup..."), bpy.context,
                                                                  {"nsided": True}),
                "Shift+RMB marking menu Cleanup...": orr._marking("SHIFT_OBJECT", "Cleanup..."),
            }),
            ("Flip about the seam", "operators.poly_symmetrize.flip", _flip_cube,
             {"Edit Mesh > Flip, seam clicked": _seam("symmetry_flip")}),
            ("Symmetrize about the seam", "operators.poly_symmetrize.symmetrize", _flip_cube,
             {"Edit Mesh > Symmetrize, seam clicked": _seam("symmetrize")}),
        ])
    finally:
        ow.store("poly_cleanup", old)

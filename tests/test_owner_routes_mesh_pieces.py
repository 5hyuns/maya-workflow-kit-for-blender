"""Owner rows (see tests/test_owner_routes.py) for the commands that split or join meshes: Mesh > Separate (object
mode and picked faces) and the Separate step of Edit Mesh > Duplicate / Extract all ask mesh_maya.separate, every
way into Mesh > Combine asks mesh_maya.combine."""
from importlib import import_module

import kit
import test_duplicate_extract_separate_one_rule as des
import test_mesh_pieces_sweep_one_rule as mp
import test_owner_routes as orr

option_windows = import_module(kit.MODULE + ".operators.option_windows")


def _human():
    des._clean()
    ob = mp._mesh_object("M", mp.HUMAN)
    mp._pick(ob)
    return ob


def _human_faces():
    ob = _human()
    mp._face_mode(ob, faces=[0, 1])
    return ob


def _two_meshes():
    des._clean()
    cube = mp._mesh_object("pCube1", des._cube_quads(0.0, 1.0), x=-2.0)
    sphere = mp._sphere("pSphere1", 2.0)
    mp._pick(cube, sphere)
    return cube, sphere


def _run(entry):
    def run(_state):
        res = entry()
        assert res == {'FINISHED'}, res
    return run


def test_mesh_pieces_rows():
    old = option_windows.saved("duplicate_face")
    try:
        option_windows.store("duplicate_face", {"separate": True, "offset": 0.0})
        orr.run_rows([
            ("Separate a mesh into its shells", "operators.mesh_maya.separate", _human,
             {name: _run(e) for name, e in mp.SEPARATE.items()}),
            ("Separate the shells of picked faces", "operators.mesh_maya.separate", _human_faces, {
                **{name: _run(e) for name, e in mp.SEPARATE_FACES.items()},
                "Edit Mesh > Duplicate (Separate on)": _run(mp._menu("Edit Mesh/Duplicate")),
                "Edit Mesh > Extract (Separate on)": _run(mp._menu("Edit Mesh/Extract")),
                "shelf Duplicate": _run(mp._shelf("DuplicateFace")),
                "shelf Extract": _run(mp._shelf("ExtractFace")),
                "Shift+RMB marking menu Duplicate Face": _run(mp._marking(mp.menus.SHIFT_FACE, "Duplicate Face")),
                "Shift+RMB marking menu Extract Faces": _run(mp._marking(mp.menus.SHIFT_FACE, "Extract Faces")),
            }),
            ("Combine meshes", "operators.mesh_maya.combine", _two_meshes,
             {name: _run(e) for name, e in mp.COMBINE.items()}),
        ])
    finally:
        option_windows.store("duplicate_face", old)
        des._clean()

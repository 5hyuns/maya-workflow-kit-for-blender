"""Owner rows (see tests/test_owner_routes.py) for the script command ``delete`` on components and the Delete key
(component.delete_components), Mesh > Triangulate on picked faces (triangulate.triangulate_faces), Edit Mesh >
Detach (edit_mesh_items.detach) and Mesh > Unsmooth on an object (menu_item_ops.run_whole_mesh): the menu items,
the Shift+right button marking menus and the script command."""
import bpy

import test_owner_routes as orr
import test_modeling_c_parity_one_rule as mc


def _plane():
    return mc._fresh('PLANE', mc.PLANE)


def _faces_picked():
    ob = _plane()
    mc._pick(ob, 'FACE', faces=[0, 3])
    return ob


def _vertex_picked():
    ob = _plane()
    mc._pick(ob, 'VERT', verts=[4])
    return ob


def _edge_picked():
    ob = _plane()
    mc._pick(ob, 'EDGE', edges=[(4, 5)])
    return ob


def _face_picked():
    ob = _plane()
    mc._pick(ob, 'FACE', faces=[0])
    return ob


def _smoothed_cube():
    mc._fresh('CUBE', {"width": 2.0, "height": 2.0, "depth": 2.0})
    assert bpy.ops.allset.menu_item(item="Mesh/Smooth") == {'FINISHED'}
    return bpy.context.object


def _delete_command(_state):
    from importlib import import_module
    import kit
    import_module(kit.MODULE + ".command_line.cmds_shim").delete("pPlane1.f[0]")


def test_modeling_c_rows():
    orr.run_rows([
        ("Delete components", "operators.component.delete_components", _face_picked, {
            "Delete key": lambda _s: orr._ok(bpy.ops.allset.delete_components()),
            "script delete pPlane1.f[0]": _delete_command,
        }),
        ("Triangulate picked faces", "operators.triangulate.triangulate_faces", _faces_picked, {
            "Mesh > Triangulate": orr._menu("Mesh/Triangulate"),
            "Shift+RMB Face > Triangulate Faces": orr._marking("SHIFT_FACE", "Triangulate Faces"),
        }),
        ("Detach points", "operators.edit_mesh_items.detach", _vertex_picked, {
            "Edit Mesh > Detach": orr._menu("Edit Mesh/Detach"),
            "Shift+RMB Vertex > Detach Components": orr._marking("SHIFT_VERTEX", "Detach Components"),
        }),
        ("Detach edges", "operators.edit_mesh_items.detach", _edge_picked, {
            "Edit Mesh > Detach": orr._menu("Edit Mesh/Detach"),
            "Shift+RMB Edge > Detach Components": orr._marking("SHIFT_EDGE", "Detach Components"),
        }),
        ("Unsmooth an object", "ui.menu_item_ops.run_whole_mesh", _smoothed_cube, {
            "Mesh > Unsmooth": orr._menu("Mesh/Unsmooth"),
            "Shift+RMB Object > Unsmooth": orr._marking("SHIFT_OBJECT", "Unsmooth"),
        }),
    ])

"""Panels (Channel Box, Attribute Editor, Properties, sidebars) don't zoom with Alt+RMB, like Maya; the Alt+RMB dolly
of the 3D View and the UV / Image Editor leaves the cursor free (it never wraps to the other side of the view)."""

from importlib import import_module

import bpy

import kit

view_nav = import_module(kit.MODULE + ".operators.view_nav")
view_nav_2d = import_module(kit.MODULE + ".operators.view_nav_2d")


def test_panels_have_no_alt_rmb_zoom():
    km = kit.maya_kc().keymaps["View2D Buttons List"]
    left = [(k.idname, k.value) for k in km.keymap_items
            if k.type == 'RIGHTMOUSE' and k.alt and not (k.shift or k.ctrl) and k.idname == "view2d.zoom"]
    assert not left, left
    # the 2D editors keep their Alt+RMB zoom (allset.nav_2d, passing on to view2d.zoom there)
    items = [k.idname for k in kit.maya_kc().keymaps["View2D"].keymap_items
             if k.type == 'RIGHTMOUSE' and k.alt and not (k.shift or k.ctrl)]
    assert "allset.nav_2d" in items, items


def test_dolly_leaves_the_cursor_free():
    for cls in (view_nav.ALLSET_OT_dolly, view_nav_2d.ALLSET_OT_dolly_2d):
        assert 'GRAB_CURSOR' not in cls.bl_options, (cls.__name__, cls.bl_options)
        assert 'BLOCKING' in cls.bl_options, cls.bl_options
    assert bpy.ops.allset.dolly.get_rna_type() is not None

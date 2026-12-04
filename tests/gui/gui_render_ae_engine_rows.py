"""Attribute Editor render rows in a real UI: a cube's shape tab with Render Stats open; in EEVEE the rows only Cycles
uses (Visible in Diffuse / Reflections / Refractions / Volume, Shadow Catcher) draw greyed with "(Cycles)", Hold-Out
plain; in Cycles all of them plain. Shots with ``--shots``."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, load_maya_layout, run, screenshot, setup, step, view3d, win  # noqa: E402

SHOTS = os.environ.get("ALLSET_GUI_SHOTS", "")
C = {"drawn": [], "errors": []}


def mod(name):
    return import_module(MODULE + name)


def shot(name):
    if SHOTS:
        screenshot(os.path.join(SHOTS, name))


def redraw():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            a.tag_redraw()


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    ae_layout, ae_rows = mod(".ui.ae_layout"), mod(".ui.ae_rows")
    for sec in ae_layout.MESH:                # Render Stats open, the sections above it closed
        sec.open = sec.name == "Render Stats"
    original = ae_rows._draw_engine_row

    def watched(layout, context, ob, target, row):
        try:
            original(layout, context, ob, target, row)
            C["drawn"].append((context.scene.render.engine, row[2][2]))
        except Exception as exc:              # noqa: BLE001 — reported by the check below
            C["errors"].append(repr(exc))
            raise
    ae_rows._draw_engine_row = watched
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.allset.create(kind='CUBE')
    bpy.context.scene.render.engine = 'BLENDER_EEVEE'
    wm = bpy.context.window_manager
    wm.allset_dock = 'ATTRIBUTE_EDITOR'
    wm.allset_ae_tab = "S"                    # the shape node
    redraw()


@step
def s_redraw():
    redraw()


@step
def s_eevee():
    shot("ae_render_stats_eevee.png")
    drawn = {attr for eng, attr in C["drawn"] if eng == 'BLENDER_EEVEE'}
    check(f"EEVEE: the Cycles-only Render Stats rows draw (greyed) ({sorted(drawn)}, errors {C['errors']})",
          {"visible_diffuse", "is_shadow_catcher"} <= drawn and not C["errors"])
    bpy.context.scene.render.engine = 'CYCLES'
    redraw()


@step
def s_cycles_redraw():
    redraw()


@step
def s_cycles():
    shot("ae_render_stats_cycles.png")
    drawn = {attr for eng, attr in C["drawn"] if eng == 'CYCLES'}
    check(f"Cycles: the same rows draw plain ({sorted(drawn)}, errors {C['errors']})",
          {"visible_diffuse", "is_shadow_catcher"} <= drawn and not C["errors"])
    bpy.context.window_manager.allset_dock = 'CHANNEL_BOX'


run()

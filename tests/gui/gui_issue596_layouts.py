"""Issue #596: Panels > Layouts lists Maya's arrangements (Single Pane, Two Panes Side by Side / Stacked, Three Panes
Split Top / Left / Bottom / Right, Four Panes, Previous / Next Arrangement) and each one lays the panels out like Maya:
the panes keep their order (a new scene: persp, side, front, top), Single Pane keeps the panel the menu belongs to,
Space brings the arrangement back, Previous / Next walk the arrangements shown."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

C = {}


def fv():
    return import_module(f"{MODULE}.ui.four_view")


def redraw():
    for a in win().screen.areas:
        a.tag_redraw()


def panel_set(key, area):
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=win(), area=area, region=region, space_data=area.spaces.active):
        return bpy.ops.allset.panel_set(key=key)


def tap(area):
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=win(), area=area, region=region, space_data=area.spaces.active,
                                   region_data=region.data):
        return bpy.ops.allset.toggle_quad_view()


def cam(area):
    """The Maya camera a 3D View panel looks through: persp, top, front or side."""
    key = import_module(f"{MODULE}.operators.view").ortho_key(area.spaces.active.region_3d)
    import re
    return "persp" if key is None else re.match(r"[A-Za-z]+", str(key)).group(0).lower()


def places():
    """{camera: (column, row)} of the panels shown: column / row of the panel's centre in the layout (0 / 1 = left /
    right, top / bottom; 0.5 = across both)."""
    placed = fv().block(win().screen)
    if not placed:
        return {}
    u = fv().union(fv().rect(a) for a in placed.values())
    out = {}
    for a in placed.values():
        r = fv().rect(a)
        x0, x1 = (r[0] - u[0]) / (u[2] - u[0]), (r[2] - u[0]) / (u[2] - u[0])
        y0, y1 = (u[3] - r[3]) / (u[3] - u[1]), (u[3] - r[1]) / (u[3] - u[1])     # from the top
        col = 0.5 if x1 - x0 > 0.75 else (0 if x0 < 0.25 else 1)
        row = 0.5 if y1 - y0 > 0.75 else (0 if y0 < 0.25 else 1)
        out[cam(a)] = (col, row)
    return out


def settle(n=6):
    for _i in range(n):
        step(redraw)


@step
def s_setup():
    setup()
    load_maya_layout()


settle(5)


@step
def s_menu():
    data = import_module(f"{MODULE}.ui.panel_menu_data")
    labels = [r[2] if r[0] == "set" else "---" for r in data.LAYOUTS]
    check(f"Panels > Layouts rows {labels}", labels == [
        "Single Pane", "Two Panes Side by Side", "Two Panes Stacked", "Three Panes Split Top", "Three Panes Split Left",
        "Three Panes Split Bottom", "Three Panes Split Right", "Four Panes", "---", "Previous Arrangement",
        "Next Arrangement"])
    area, _r = view3d()
    check("Two Panes Side by Side -> FINISHED", panel_set("ARR_VERTICAL2", area) == {'FINISHED'})


settle()


@step
def s_two():
    p = places()
    check(f"a new scene's two panes: persp | side {p}", p == {"persp": (0, 0.5), "side": (1, 0.5)})
    C["area"] = fv().block(win().screen)["persp"]
    check("Three Panes Split Top -> FINISHED", panel_set("ARR_TOP3", C["area"]) == {'FINISHED'})


settle(10)


@step
def s_top3():
    p = places()
    check(f"Three Panes Split Top: persp | side over front {p}",
          p == {"persp": (0, 0), "side": (1, 0), "front": (0.5, 1)})
    check("every panel of the arrangement found", fv().whole_on(win().screen))
    panel_set("ARR_QUAD", fv().block(win().screen)["side"])


settle(10)


@step
def s_quad():
    p = places()
    check(f"Four Panes keeps the order: persp | side over top | front {p}",
          p == {"persp": (0, 0), "side": (1, 0), "top": (0, 1), "front": (1, 1)})
    for cfg, want in (("ARR_LEFT3", {"persp": (0, 0), "side": (1, 0.5), "front": (0, 1)}),):
        C["want"] = (cfg, want)
    panel_set("ARR_LEFT3", fv().block(win().screen)["persp"])


settle(10)


@step
def s_left3():
    cfg, want = C["want"]
    p = places()
    check(f"Three Panes Split Left: persp over front | side {p}", p == want)
    panel_set("ARR_BOTTOM3", fv().block(win().screen)["persp"])


settle(10)


@step
def s_bottom3():
    p = places()
    check(f"Three Panes Split Bottom: persp over front | side {p}",
          p == {"persp": (0.5, 0), "front": (0, 1), "side": (1, 1)})
    panel_set("ARR_RIGHT3", fv().block(win().screen)["persp"])


settle(10)


@step
def s_right3():
    p = places()
    check(f"Three Panes Split Right: persp | side over front {p}",
          p == {"persp": (0, 0.5), "side": (1, 0), "front": (1, 1)})
    panel_set("ARR_HORIZONTAL2", fv().block(win().screen)["persp"])


settle(10)


@step
def s_stacked():
    p = places()
    check(f"Two Panes Stacked: persp over side {p}", p == {"persp": (0.5, 0), "side": (0.5, 1)})
    panel_set("ARR_QUAD", fv().block(win().screen)["persp"])


settle(10)


@step
def s_single_pane():
    check("Four Panes again", len(places()) == 4)
    front = fv().block(win().screen)["front"]
    panel_set("ARR_SINGLE", front)


settle()


@step
def s_single_check():
    panes = fv().panes(win().screen)
    check(f"Single Pane keeps the panel the menu belongs to ({[cam(a) for a in panes]})",
          len(panes) == 1 and cam(panes[0]) == "front")
    tap(panes[0])


settle()


@step
def s_space_back():
    p = places()
    check(f"Space brings the arrangement back as it was {p}",
          p == {"persp": (0, 0), "side": (1, 0), "top": (0, 1), "front": (1, 1)})
    area = fv().block(win().screen)["persp"]
    check("Previous Arrangement -> FINISHED", panel_set("ARR_PREV", area) == {'FINISHED'})


settle()


@step
def s_prev():
    panes = fv().panes(win().screen)
    check(f"Previous Arrangement: the single front panel ({[cam(a) for a in panes]})",
          len(panes) == 1 and cam(panes[0]) == "front")
    panel_set("ARR_PREV", panes[0])


settle(10)


@step
def s_prev2():
    p = places()
    check(f"Previous Arrangement again: Four Panes {p}",
          p == {"persp": (0, 0), "side": (1, 0), "top": (0, 1), "front": (1, 1)})
    panel_set("ARR_NEXT", fv().block(win().screen)["persp"])


settle(10)


@step
def s_next():
    panes = fv().panes(win().screen)
    check(f"Next Arrangement: the single front panel again ({[cam(a) for a in panes]})",
          len(panes) == 1 and cam(panes[0]) == "front")
    C["single"] = panes[0]
    panel_set("ARR_VERTICAL2", panes[0])


settle()


@step
def s_swap():
    # from one panel an arrangement starts with that panel: front changes places with persp in pane 1
    p = places()
    check(f"from the front panel alone: front | side {p}", p == {"front": (0, 0.5), "side": (1, 0.5)})
    import_module(f"{MODULE}.switch").set_mode(False)


settle(4)


@step
def s_blender():
    n = sum(1 for a in win().screen.areas if a.type == 'VIEW_3D')
    check(f"switching to Blender folds the arrangement back ({n} 3D Views)", n == 1)


run()

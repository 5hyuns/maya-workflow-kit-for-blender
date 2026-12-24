"""Owner rows (see tests/test_owner_routes.py) for the handle of a new nonlinear deformer: every way to make Bend,
Flare, Sine, Squash, Twist or Wave places and sizes its handle in one place (operators/deformers.nonlinear_handle)."""

import bpy

import test_owner_routes as orr
import test_nonlinear_handle_fit_one_rule as nh

TYPES = nh.TYPES


def test_nonlinear_handle_rows():
    def made():
        nh._fresh()
        ob = nh._cube()
        nh._pick(ob)
        return ob

    entries = {f"Deform > Nonlinear > {t}": (lambda t: lambda ob: nh._menu(t)(ob))(t) for t in TYPES}
    entries.update({f"{t} Options": (lambda t: lambda ob: nh._window(t)(ob))(t) for t in TYPES})
    entries.update({f"script nonLinear -type {t.lower()}": (lambda t: lambda ob: nh._script(t)(ob))(t) for t in TYPES})
    entries["allset.nonlinear"] = lambda ob: orr._ok(bpy.ops.allset.nonlinear(method='BEND'))
    orr.run_rows([("Nonlinear: handle place and size", "operators.deformers.nonlinear_handle", made, entries)])
    nh._fresh()

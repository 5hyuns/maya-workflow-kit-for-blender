"""The script commands treat the attributes of twist, squash, flare, sine, wave, wrap, proximityWrap and
textureDeformer nodes like Maya: each attribute the kit has a row for takes its Maya short name (twist1.sa,
squash1.mp, sine1.wav, wave1.dp, textureDeformer1.s ...) in setAttr / getAttr / objExists, listAttr -sn gives it,
listAttr -k lists the keyable ones in Maya's order, and setAttr past a hard limit is an error with the long name that
keeps the value. Bool and enum attributes have hard limits too (bool 0..1, shrinkWrap Projection 0..4): setAttr
shrinkWrap1.reverse 2 or shrinkWrap1.prj 7 is Maya's error and the value stays."""

from importlib import import_module

import kit
import test_deformer_attrs_one_rule as da

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
runner = import_module(kit.MODULE + ".command_line.runner")
deformers = import_module(kit.MODULE + ".operators.deformers")

# Maya's keyable attributes of each node, in Maya's listAttr -k order, with their short names, that the kit has rows
# for (Maya keyable attributes the kit has no row for are left out)
KEYABLE = {
    "twist": [("envelope", "en"), ("startAngle", "sa"), ("endAngle", "ea"), ("lowBound", "lb"),
              ("highBound", "hb")],
    "squash": [("envelope", "en"), ("factor", "fac"), ("expand", "exp"), ("maxExpandPos", "mp"),
               ("startSmoothness", "ss"), ("endSmoothness", "es"), ("lowBound", "lb"), ("highBound", "hb")],
    "flare": [("envelope", "en"), ("startFlareX", "sfx"), ("startFlareZ", "sfz"), ("endFlareX", "efx"),
              ("endFlareZ", "efz"), ("curve", "crv"), ("lowBound", "lb"), ("highBound", "hb")],
    "sine": [("envelope", "en"), ("amplitude", "amp"), ("wavelength", "wav"), ("offset", "off"), ("dropoff", "dr"),
             ("lowBound", "lb"), ("highBound", "hb")],
    "wave": [("envelope", "en"), ("amplitude", "amp"), ("wavelength", "wav"), ("offset", "off"), ("dropoff", "dr"),
             ("dropoffPosition", "dp"), ("minRadius", "mnr"), ("maxRadius", "mxr")],
    "wrap": [("envelope", "en")],
    "proximityWrap": [("envelope", "en")],
    "textureDeformer": [("strength", "s"), ("offset", "o")],
}

NONLINEAR = ("twist", "squash", "flare", "sine", "wave")

# setAttr past a hard limit: (attribute as typed, value, long name in the error, "past" / "below", the limit)
PAST = {
    "twist": [("twist1.lb", 5, "lowBound", "past", "0"), ("twist1.highBound", -1, "highBound", "below", "0"),
              ("twist1.en", 3, "envelope", "past", "2")],
    "squash": [("squash1.mp", 1.0, "maxExpandPos", "past", "0.99"),
               ("squash1.maxExpandPos", 0.0, "maxExpandPos", "below", "0.01"),
               ("squash1.exp", -1, "expand", "below", "0"), ("squash1.ss", 2, "startSmoothness", "past", "1"),
               ("squash1.es", -0.5, "endSmoothness", "below", "0")],
    "flare": [("flare1.lb", 1, "lowBound", "past", "0"), ("flare1.en", -3, "envelope", "below", "-2")],
    "sine": [("sine1.wav", 0, "wavelength", "below", "0.001"), ("sine1.dr", 2, "dropoff", "past", "1"),
             ("sine1.dropoff", -2, "dropoff", "below", "-1")],
    "wave": [("wave1.wav", 0.05, "wavelength", "below", "0.1"), ("wave1.dp", 2, "dropoffPosition", "past", "1"),
             ("wave1.mnr", -1, "minRadius", "below", "0"), ("wave1.mxr", -1, "maxRadius", "below", "0")],
    "wrap": [("wrap1.en", 3, "envelope", "past", "2")],
    "proximityWrap": [("proximityWrap1.envelope", -2.5, "envelope", "below", "-2")],
}


def _nonlinear(kind):
    def make(ob):
        da._pick(ob)
        got = cmds.nonLinear(ob.name, type=kind)
        assert got[0] == f"{kind}1", got
    return make


def _scene(base):
    da._clean()
    ob = da._cube()
    (_nonlinear(base) if base in NONLINEAR else da.MAKE[base])(ob)
    md = next(m for m in ob.modifiers if deformers.base_of(m) == base)
    da._pick(ob)
    return ob, md


def _value_of(long):
    """A value inside the attribute's hard limits."""
    return {"lowBound": -0.5, "highBound": 0.5, "startAngle": 30.0, "endAngle": 45.0, "maxRadius": 2.0,
            "wavelength": 1.5}.get(long, 0.5)


def _same(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) == bool(b)
    return abs(float(a) - float(b)) < 1e-4


def _raises(run, text):
    try:
        run()
    except RuntimeError as e:
        assert str(e) == text, (str(e), text)
    else:
        raise AssertionError(f"no error: {text}")


def test_short_names_and_keyable_order():
    for base, want in KEYABLE.items():
        _ob, md = _scene(base)
        node = md.name
        assert node == f"{base}1", (base, node)
        longs = [lg for lg, _s in want]
        assert cmds.listAttr(node, k=True) == longs, (base, cmds.listAttr(node, k=True), longs)
        assert cmds.listAttr(node, k=True, sn=True) == [s for _l, s in want], (base, cmds.listAttr(node, k=True,
                                                                                                    sn=True))
        rows = cmds.listAttr(node)
        for long, short in want:
            assert long in rows, (base, long, rows)
            v = _value_of(long)
            cmds.setAttr(f"{node}.{short}", v)
            assert _same(cmds.getAttr(f"{node}.{long}"), v), (base, short, cmds.getAttr(f"{node}.{long}"), v)
            assert _same(cmds.getAttr(f"{node}.{short}"), v), (base, short)
            assert cmds.objExists(f"{node}.{short}"), (base, short)
        print(base, longs)


def test_set_attr_past_a_hard_limit():
    """Past a hard limit: Maya's error with the long name (also when the short name was typed), the value stays."""
    for base, rows in PAST.items():
        _ob, md = _scene(base)
        node = md.name
        for typed, v, long, side, limit in rows:
            before = cmds.getAttr(f"{node}.{long}")
            word = "past its maximum" if side == "past" else "below its minimum"
            _raises(lambda: cmds.setAttr(typed, v),
                    f"setAttr: Cannot set the attribute '{node}.{long}' {word} value of {limit}.")
            assert _same(cmds.getAttr(f"{node}.{long}"), before), (typed, cmds.getAttr(f"{node}.{long}"), before)
        print(base, len(rows))
    # soft limits only: accepted
    _scene("squash")
    cmds.setAttr("squash1.fac", 20)
    assert _same(cmds.getAttr("squash1.factor"), 20)
    _scene("sine")
    cmds.setAttr("sine1.amp", 8)
    assert _same(cmds.getAttr("sine1.amplitude"), 8)


def test_bool_and_enum_past_their_range():
    _ob, md = _scene("shrinkWrap")
    assert md.name == "shrinkWrap1", md.name
    rev = cmds.getAttr("shrinkWrap1.reverse")
    for typed, v, word, limit in (("shrinkWrap1.reverse", 2, "past its maximum", 1),
                                  ("shrinkWrap1.reverse", -1, "below its minimum", 0),
                                  ("shrinkWrap1.rev", 2, "past its maximum", 1)):
        _raises(lambda: cmds.setAttr(typed, v),
                f"setAttr: Cannot set the attribute 'shrinkWrap1.reverse' {word} value of {limit}.")
        assert _same(cmds.getAttr("shrinkWrap1.reverse"), rev)
    prj = cmds.getAttr("shrinkWrap1.projection")
    for typed, v, word, limit in (("shrinkWrap1.projection", 7, "past its maximum", 4),
                                  ("shrinkWrap1.projection", -1, "below its minimum", 0),
                                  ("shrinkWrap1.prj", 7, "past its maximum", 4)):
        _raises(lambda: cmds.setAttr(typed, v),
                f"setAttr: Cannot set the attribute 'shrinkWrap1.projection' {word} value of {limit}.")
        assert cmds.getAttr("shrinkWrap1.projection") == prj
    for long in ("closestIfNoIntersection", "bidirectional", "boundingBoxCenter", "alongX", "alongY", "alongZ"):
        _raises(lambda: cmds.setAttr(f"shrinkWrap1.{long}", 2),
                f"setAttr: Cannot set the attribute 'shrinkWrap1.{long}' past its maximum value of 1.")
    # inside the range: set (Projection 4 = Closest)
    cmds.setAttr("shrinkWrap1.prj", 4)
    assert cmds.getAttr("shrinkWrap1.projection") == 4
    cmds.setAttr("shrinkWrap1.rev", 1)
    assert _same(cmds.getAttr("shrinkWrap1.reverse"), True)
    cmds.setAttr("shrinkWrap1.reverse", False)
    assert _same(cmds.getAttr("shrinkWrap1.reverse"), False)


def test_limit_from_the_command_line():
    """The Command Line / Script Editor run the same setAttr: the error line, the value kept."""
    _scene("shrinkWrap")
    res = runner.run('cmds.setAttr("shrinkWrap1.prj", 7)', remember=False)
    assert res.error and "'shrinkWrap1.projection' past its maximum value of 4." in res.text, res.text
    assert cmds.getAttr("shrinkWrap1.projection") == 0
    _scene("squash")
    res = runner.run('cmds.setAttr("squash1.mp", 1)', remember=False)
    assert res.error and "'squash1.maxExpandPos' past its maximum value of 0.99." in res.text, res.text
    assert _same(cmds.getAttr("squash1.maxExpandPos"), 0.5)

"""#1040 in a real UI (Maya Workflow Kit layout, the big view switched to the Graph Editor, View > Tangents > On
Active Keys): the first and the last key of a curve selected. Shift + click on a key's tangent handle turns that key
into a handle selection and leaves the other key a selected key; with both handles picked that way one middle drag
turns both tangents and no key moves; Shift + click on a picked handle changes nothing; with one key a handle
selection and the other a selected key, one middle drag turns the tangent and moves the key. A plain click on one
handle deselects the other key, whose handles go away: a click there is a click on empty space and Shift + click
adds nothing, like Maya."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, run, step  # noqa: E402
import handles1040 as h  # noqa: E402

GUI_TIMEOUT = 300
C = {}

h.install('ACTIVE')


# --- keys selected, Shift + click on each handle ------------------------------------------------------------------

@step
def s_start():
    check(f"handles show on the two selected keys, none picked ({h.shown()}, {h.picked()}, keys {h.keys()})",
          h.shown() == [0, 1] and h.picked() == [] and h.keys() == [True, True])


h.click("h5", shift=True)


@step
def s_first():
    check(f"Shift + click on the first key's handle: that key is a handle selection, the last key stays a selected "
          f"key ({h.flags()})", h.flags() == [(False, True, False), (True, True, True)])
    check(f"... one handle picked, both keys' handles shown ({h.picked()}, {h.shown()})",
          h.picked() == [(0, 0)] and h.shown() == [0, 1])


h.click("h5", shift=True)


@step
def s_first_again():
    check(f"Shift + click on it again changes nothing ({h.flags()})",
          h.flags() == [(False, True, False), (True, True, True)])


h.click("h25", shift=True)


@step
def s_second():
    check(f"Shift + click on the last key's handle: both keys are handle selections ({h.flags()})",
          h.flags() == [(False, True, False), (False, False, True)])
    check(f"... two handles picked ({h.picked()})", h.picked() == [(0, 0), (1, 1)])


h.click("h25", shift=True)
h.click("h5", shift=True)


@step
def s_second_again():
    check(f"Shift + click on either picked handle changes nothing ({h.flags()})",
          h.flags() == [(False, True, False), (False, False, True)])


h.middle_drag(40)


@step
def s_both_turn():
    a = [h.angle(0, 0), h.angle(1, 1)]
    check(f"a middle drag 40 px up turns both tangents ({h.C['before']['angles']} -> {a} degrees)",
          h.C["before"]["angles"] == [-135.0, -45.0] and abs(a[0] - 172.5) < 1.0 and abs(a[1] - 7.5) < 1.0)
    check(f"... the keys stay at 1 and 3 ({h.values()}, frames {h.frames()}, moved {h.moved_px()} px)",
          h.values() == [0.01, 0.03] and h.frames() == [5.0, 25.0] and h.moved_px() == [0.0, 0.0])
    check(f"... both handles still picked ({h.picked()})", h.picked() == [(0, 0), (1, 1)])


# --- one key a handle selection, the other a selected key: one middle drag does both -------------------------------

h.start()
h.click("h5", shift=True)
h.middle_drag(40)


@step
def s_mixed():
    a = [h.angle(0, 0), h.angle(1, 1)]
    check(f"with the first key's handle picked and the last key selected, a middle drag 40 px up turns the first "
          f"key's tangent ({h.C['before']['angles'][0]} -> {a[0]} degrees)", abs(a[0] - 172.5) < 1.0)
    check(f"... and moves the last key 40 px up with its tangent as it was (keys moved {h.moved_px()} px, its "
          f"tangent {a[1]} degrees, frames {h.frames()})",
          h.moved_px() == [0.0, 40.0] and a[1] == -45.0 and h.frames() == [5.0, 25.0])
    check(f"... the first key stays at 1 ({h.values()[0]}), the selection is as before ({h.flags()})",
          h.values()[0] == 0.01 and h.flags() == [(False, True, False), (True, True, True)])
    C["mixed"] = (h.values(), a)


h.undo()


@step
def s_mixed_undo():
    a = [h.angle(0, 0), h.angle(1, 1)]
    check(f"one Ctrl+Z takes the whole drag back ({C['mixed']} -> {h.values()}, {a})",
          h.values() == [0.01, 0.03] and a == [-135.0, -45.0])


# --- a plain click on one handle: the other key's handles go away ---------------------------------------------------

h.start()
h.click("h5")


@step
def s_plain():
    check(f"a click on the first key's handle leaves only that handle selected ({h.flags()})",
          h.flags() == [(False, True, False), (False, False, False)])
    check(f"... and only that key's handles shown ({h.shown()})", h.shown() == [0])


h.click("h25", shift=True)


@step
def s_plain_shift():
    check(f"Shift + click where the last key's handle was adds nothing ({h.flags()}, shown {h.shown()})",
          h.flags() == [(False, True, False), (False, False, False)] and h.shown() == [0])


h.middle_drag(40)


@step
def s_plain_drag():
    a = [h.angle(0, 0), h.angle(1, 1)]
    check(f"... a middle drag 40 px up turns only the first key's tangent ({h.C['before']['angles']} -> {a} "
          f"degrees, keys moved {h.moved_px()} px)",
          abs(a[0] - 172.5) < 1.0 and a[1] == -45.0 and h.moved_px() == [0.0, 0.0])


h.start()
h.click("h5")
h.click("h25")


@step
def s_plain_click_away():
    check(f"a click where the last key's handle was acts like a click on empty space: nothing is selected "
          f"({h.flags()}, shown {h.shown()})",
          h.flags() == [(False, False, False), (False, False, False)] and h.shown() == [])


h.middle_drag(40)


@step
def s_nothing_moves():
    a = [h.angle(0, 0), h.angle(1, 1)]
    check(f"... and a middle drag moves nothing ({a} degrees, {h.values()}, moved {h.moved_px()} px)",
          a == [-135.0, -45.0] and h.values() == [0.01, 0.03] and h.moved_px() == [0.0, 0.0])


run()

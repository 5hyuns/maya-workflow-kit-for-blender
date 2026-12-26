"""#1040 in a real UI (Maya Workflow Kit layout, the big view switched to the Graph Editor, View > Tangents > On
Active Keys): the first and the last key of a curve selected. Shift + click on a key's tangent handle turns that key
into a handle selection and leaves the other key a selected key; with both handles picked that way one middle drag
turns both tangents and no key moves; Shift + click on a picked handle changes nothing, like Maya."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, run, step  # noqa: E402
import handles1040 as h  # noqa: E402

GUI_TIMEOUT = 300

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


run()

"""#1040 in a real UI with View > Tangents > Always (Maya Workflow Kit layout, the big view switched to the Graph
Editor): a click on one key's tangent handle, then Shift + click on another key's handle picks both, and one middle
drag turns both tangents while the keys stay; Shift + click on a picked handle changes nothing; Ctrl + click on a
handle leaves only that one picked, like Maya. The same with the two keys selected first and with nothing selected."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, run, step  # noqa: E402
import handles1040 as h  # noqa: E402

GUI_TIMEOUT = 300


def flow(name, state):
    h.start(state)

    @step
    def s_start():
        check(f"{name}: every key's handles show ({h.shown()}, picked {h.picked()}, keys {h.keys()})",
              h.shown() == [0, 1] and h.picked() == [] and h.keys() == [s == 'key' for s in state])

    h.click("h5")

    @step
    def s_click():
        check(f"{name}: a click on the first key's handle picks only it ({h.flags()})",
              h.flags() == [(False, True, False), (False, False, False)])

    h.click("h25", shift=True)

    @step
    def s_shift():
        check(f"{name}: Shift + click on the last key's handle adds it ({h.flags()})",
              h.flags() == [(False, True, False), (False, False, True)])

    h.click("h25", shift=True)
    h.click("h5", shift=True)

    @step
    def s_again():
        check(f"{name}: Shift + click on either picked handle changes nothing ({h.flags()})",
              h.flags() == [(False, True, False), (False, False, True)])

    h.middle_drag(40)

    @step
    def s_drag():
        a = [h.angle(0, 0), h.angle(1, 1)]
        check(f"{name}: a middle drag 40 px up turns both tangents ({h.C['before']['angles']} -> {a} degrees)",
              abs(a[0] - 172.5) < 1.0 and abs(a[1] - 7.5) < 1.0)
        check(f"{name}: ... the keys stay at 1 and 3 ({h.values()}, moved {h.moved_px()} px)",
              h.values() == [0.01, 0.03] and h.moved_px() == [0.0, 0.0])

    h.start(state)
    h.click("h5")
    h.click("h25", ctrl=True)

    @step
    def s_ctrl():
        check(f"{name}: after a click on the first key's handle, Ctrl + click on the last key's handle leaves only "
              f"that one picked ({h.flags()})", h.flags() == [(False, False, False), (False, False, True)])

    h.start(state)
    h.click("h5")
    h.click("h25")

    @step
    def s_plain():
        check(f"{name}: ... and so does a plain click ({h.flags()})",
              h.flags() == [(False, False, False), (False, False, True)])


h.install('ALWAYS')
flow("two keys selected", ('key', 'key'))
flow("nothing selected", (None, None))
run()

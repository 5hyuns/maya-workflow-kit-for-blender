# SPDX-License-Identifier: GPL-3.0-or-later
"""The range of a Shift click in a Maya list (the Outliner, the Graph Editor's channel list): the one rule both
lists follow. A Shift click, with or without Ctrl, adds the rows from the clicked row to the nearest row already
picked; the rows picked before stay picked.
"""


def nearest_picked(picked, at):
    """Index of the picked row nearest to row ``at``, the row a Shift click on ``at`` ranges from. ``picked``:
    indices of the picked rows (``at`` itself does not count). Two rows equally near: the upper one. None when no
    other row is picked (the click then picks only its own row)."""
    return min((i for i in picked if i != at), key=lambda i: (abs(i - at), i), default=None)

"""Owner rows (see tests/test_owner_routes.py) for a key or an editor button that runs a command with options of its
own: its ``invoke`` takes the option window's values (saved, else factory) through the one owner
(operators/op_option_windows.load), like the plain menu item."""
import test_owner_routes as orr
import test_saved_options_entries_one_rule as se


def _invoked(op_id):
    def run(_state):
        se._invoke(op_id)
    return run


def test_key_and_button_rows():
    entries = {f"{op_id} key (operator invoke)": _invoked(op_id) for op_id, _path, _name, _value in se.COMMANDS}
    entries["Pose Editor > Create Pose Interpolator button"] = se.pose_editor_button
    entries["Outliner > Sets > Create Set"] = se.outliner_create_set_button
    orr.run_rows([
        ("A key or editor button run takes the option window's values", "operators.op_option_windows.load",
         se.so._clear, entries),
    ])
    se.so._clear()

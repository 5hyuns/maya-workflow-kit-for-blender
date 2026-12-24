"""Owner rows (see tests/test_owner_routes.py) for Mirror Joints at a posed frame: every way to run it gives the copies
their source's posed Translate and Scale through the one owner (operators/joints.set_copy_offset), from Pose mode now
and from Edit mode when the session ends."""
import test_owner_routes as orr
import test_joint_keyed_edits_maya_one_rule as ke
import test_mirror_posed_frame_one_rule as mp


def _posed():
    arm = ke._scene()
    ke._frame(10)
    return arm


def test_mirror_posed_rows():
    with ke._window():
        orr.run_rows([
            ("Mirror Joints copies the posed Translate and Scale", "operators.joints.set_copy_offset", _posed, {
                "Skeleton > Mirror Joints": mp._menu,
                "Mirror Joints Options > Mirror": ke._mirror_op("ORIENTATION"),
                "Mirror Joints from Edit mode": mp._edit_mode("BEHAVIOR"),
            }),
        ])
    ke.jor._clean()

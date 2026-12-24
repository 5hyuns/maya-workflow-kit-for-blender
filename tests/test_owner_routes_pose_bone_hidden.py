"""Owner rows (see tests/test_owner_routes.py) for a joint's visibility in Pose / Object Mode: the manipulator, the
joint pick, the Joint Tool's branch pick, the joint labels and the root joints all ask the one owner
(compat.bone_hidden, the pose bone's hide flag)."""
import test_owner_routes as orr
import test_pose_bone_hidden_one_rule as ph


def test_pose_bone_hidden_rows():
    orr.run_rows([
        ("A joint is hidden in Pose / Object Mode by its pose bone", "compat.bone_hidden", ph._scene, dict(ph.ENTRIES)),
    ])
    ph._clear()

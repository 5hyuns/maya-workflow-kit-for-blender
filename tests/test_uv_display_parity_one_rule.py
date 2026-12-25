"""UV Editor View / Image / Textures switches start like Maya's: Wireframe on (Shaded off), UV Distortion off, Texture
Borders on, the Isolate Select and UV Position Heads-Up Display items on, Pixel Snap off, Checker Map off."""
import bpy

import test_uv_parity_a_one_rule as pa


def test_uv_editor_switches_start_like_maya():
    wm = bpy.context.window_manager
    assert wm.allset_uv_face_colors is False            # View > Wireframe checked, View > Shaded not
    assert wm.allset_uv_distortion is False
    assert wm.allset_uv_texture_borders is True
    assert wm.allset_uv_hud_isolate is True
    assert wm.allset_uv_hud_position is True
    with pa._uv_area():
        space = bpy.context.space_data
        assert space.uv_editor.pixel_round_mode == 'DISABLED'
        img = space.image
        assert img is None or "checker" not in img.name.lower(), img

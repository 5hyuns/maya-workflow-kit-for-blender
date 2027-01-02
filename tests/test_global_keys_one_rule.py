"""Maya's global hotkeys work wherever the mouse is; an editor's own hotkeys come first there (#1048).

``TABLE``: every global Maya hotkey the kit binds x the parts of the window. A letter says what the keymaps of that part
have first for the key: "O" the hotkey's own command, "x" something else, "-" nothing. The letters come from the keymap
data alone (an item can still pass the key on); tests/gui/gui_global_keys_places.py presses the keys."""

from importlib import import_module

import kit


def m(name):
    return import_module(f"{kit.MODULE}.{name}")


# part of the window -> the keymaps a key goes through there, in order (Object Mode)
CHAINS = {
    "3D View": ("Object Non-modal", "Object Mode", "3D View Generic", "3D View", "Frames", "Window", "Screen"),
    "Tool Box tools": ("3D View Generic", "View2D Buttons List", "Window", "Screen"),
    "Outliner": ("Outliner", "View2D Buttons List", "Frames", "Window", "Screen"),
    "Channel Box": ("View2D Buttons List", "Property Editor", "Frames", "Window", "Screen"),
    "Time Slider": ("Time Scrub", "Dopesheet Generic", "Dopesheet", "View2D", "Frames", "Window", "Screen"),
    "Shelf": ("Image Generic", "Image", "View2D", "Frames", "Window", "Screen"),
    "Bars": ("Window", "Screen"),
}
# items that act over the Hypergraph only
HYPERGRAPH = ("allset.hg_key", "allset.hg_frame")
# "Maya key command" -> one letter per part of ``CHAINS``
TABLE = {
    "Ctrl+Shift+A SelectAll": "O-x-x--", "Ctrl+Shift+C CreateCameraFromView": "O------",
    "Alt+D SelectNone": "O------", "Ctrl+D Duplicate": "OOOOOOO", "Ctrl+Shift+D DuplicateSpecial": "O------",
    "Z Undo": "OOOOOOO", "Ctrl+Z Undo": "xxxxxxx", "Shift+Z Redo": "OOOOOOO", "Ctrl+Q Quit": "OOOOOOO",
    "Ctrl+O OpenScene": "OOOOOOO", "Ctrl+N NewScene": "OOOOOOO", "Ctrl+S SaveScene": "OOOOOOO",
    "Ctrl+Shift+S SaveSceneAs": "OOOOOOO", "Ctrl+Alt+S IncrementAndSave": "OOOOOOO",
    "Ctrl+R CreateReference": "OOOOOxO", "Ctrl+G Group": "OOOOOOO", "Ctrl+Shift+I InvertSelection": "O------",
    "Ctrl+X CutSelected": "O-O----", "Ctrl+C CopySelected": "O-x-x--", "Ctrl+V PasteSelected": "O-x-x--",
    "Ctrl+Y Redo": "OOOOOOO", "Ins EnterEditMode": "O------", "A SelectAllMarkingMenu": "OOxOOOO",
    "Shift+A FrameAllInAllViews": "O------", "Ctrl+A ShowAttributeEditorOrChannelBox": "O-x-O--",
    "F FrameSelectedWithoutChildren": "O-x-xx-", "Shift+F FrameSelectedWithoutChildrenInAllViews": "O------",
    "Ctrl+Shift+F FrameSelectedInAllViews": "O------", "[ UndoViewChange": "O---x--", "] RedoViewChange": "O---x--",
    "Alt+Z UndoViewChange": "O------", "Alt+Y RedoViewChange": "O------", "Home GoToDefaultView": "O------",
    "Alt+P CameraModeToggle": "O------", "Shift+D DuplicateWithTransform": "O------",
    "Alt+Shift+D DeleteHistory": "O------", "P Parent": "OOOOOOO", "Shift+P Unparent": "OOOOOOO",
    "F8 SelectToggleMode": "OOOOOOO", "F9 SelectVertexMask": "OOOOOOO", "F10 SelectEdgeMask": "OOOOOOO",
    "F11 SelectFacetMask": "OOOOOOO", "F12 SelectUVMask": "OxxxxOx", "Alt+F12 SelectMeshUVShell": "O----O-",
    "F7 SelectMultiComponentMask": "OOOOOOO", "Ctrl+F9 ConvertSelectionToVertices": "-------",
    "Ctrl+F10 ConvertSelectionToEdges": "-------", "Ctrl+F11 ConvertSelectionToFaces": "-------",
    "> GrowPolygonSelectionRegion": "-------", "Ctrl+> GrowLoopPolygonSelectionRegion": "-------",
    "< ShrinkPolygonSelectionRegion": "-------", "Ctrl+< ShrinkLoopPolygonSelectionRegion": "-------",
    "H ToggleVisibilityAndKeepSelection": "OOOOOOO", "X SnapToGridPress": "OOOOOOO",
    "Shift+X SnapToGridPress": "O---x--", "Ctrl+H HideSelectedObjects": "OOOOOOO",
    "Shift+H ShowSelectedObjects": "OOOOOOO", "Ctrl+Shift+H ShowLastHidden": "OOOOOOO",
    "Alt+H HideUnselectedObjects": "OOOOOOO", "Ctrl+Alt+H ShowAllPolyComponents": "-------",
    "C SnapToCurvePress": "OOOOOOO", "Shift+C SnapToCurvePress": "O------", "V SnapToPointPress": "OOOOOOO",
    "Shift+V SnapToPointPress": "O------", "Q SelectToolOptionsMarkingMenu": "OOOOOOO",
    "Shift+Q SelectComponentToolMarkingMenu": "O------", "Alt+Q SelectPolygonToolMarkingMenu": "O---x--",
    "Ctrl+M ToggleMainMenubar": "OOOOOOO", "Shift+M TogglePanelMenubar": "OOOOOOO",
    "Ctrl+Shift+M ToggleModelEditorBars": "O-x----", "Shift+J MoveRotateScaleToolToggleSnapRelativeMode": "O------",
    "J MoveRotateScaleToolToggleSnapMode": "O---xx-", "W TranslateToolWithSnapMarkingMenu": "OOOOOOO",
    "E RotateToolWithSnapMarkingMenu": "OOOOOOO", "R ScaleToolWithSnapMarkingMenu": "OOOOOOO",
    "Ctrl+T UniversalManip": "O------", "T ShowManipulators": "O---x--", "Y NonSacredTool": "O------",
    "Ctrl+Shift+Q QuadDrawToolNameCommand": "O------", "Ctrl+Shift+X MultiCutToolNameCommand": "O------",
    "F2 ShowModelingUI": "OOOOOOO", "F3 ShowRiggingUI": "OOOOOOO", "F4 ShowAnimationUI": "OOOOOOO",
    "F5 ShowDynamicsUI": "OOOOOOO", "F6 ShowRenderingUI": "OOOOOOO", "S SetKey": "OOOOOOO",
    "Alt+V PlaybackToggle": "O-OOOO-", "Alt+Shift+V GoToMinFrame": "O-OOOO-", "K TimeDraggerToolActivate": "OOxOOOO",
    "I InsertKeyToolActivate": "-----x-", "0 DefaultQualityDisplay": "O------", "1 LowQualityDisplay": "OOOOOOO",
    "2 MediumQualityDisplay": "OOOOOOO", "3 HighQualityDisplay": "OOOOOOO", "4 DisplayWireframe": "OOOOOOO",
    "5 DisplayShaded": "OOOOOOO", "6 DisplayShadedAndTextured": "OOOOOOO", "7 DisplayLight": "OOOOOOO",
    "Ctrl+% ToggleUseDefaultMaterial": "O------", "Ctrl+1 ToggleIsolateSelect": "O------",
    "Alt+A CycleDisplayMode": "O------", "Shift+I SelectIsolate": "O------", "Space ShowHotbox": "OOOOOOO",
    "D EnterEditModePress": "OOOOOOO", "Ctrl+Alt+, SelectPreviousKey": "OOOOOOO",
    "Ctrl+Alt+. SelectNextKey": "OOOOOOO", ", PreviousKey": "O-OOOO-", "Alt+, PreviousFrame": "O-OOOO-",
    ". NextKey": "O-xOOO-", "Alt+. NextFrame": "O-OOOO-", "G RepeatLast": "OOOOxOO",
    "Shift+G RepeatLastActionAtMousePosition": "O------", "Up PickWalkUp": "O-x----", "Down PickWalkDown": "O-x----",
    "Left PickWalkLeft": "O-x-x--", "Right PickWalkRight": "O-x-x--", "Ctrl+PgUp PickWalkIn": "O------",
    "Ctrl+PgDown PickWalkOut": "O------", "Alt+Up MoveUp": "O------", "Alt+Down MoveDown": "O------",
    "Alt+Left MoveLeft": "O------", "Alt+Right MoveRight": "O------", "Ctrl+Backspace DeletePolyElements": "-------",
    "Ctrl+Del DeletePolyElements": "-------", "Ctrl+Alt+Left PolySpinEdgeBackward": "-------",
    "Ctrl+Alt+Right PolySpinEdgeForward": "-------", "Ctrl+E PolyExtrude": "O------",
    "Ctrl+B BevelPolygon": "O------", "- DecreaseManipulatorSize": "O----O-", "= IncreaseManipulatorSize": "O----O-",
    "+ IncreaseManipulatorSize": "O----O-", "Shift+W SetKeyTranslate": "OOOOOOO", "Shift+E SetKeyRotate": "OOOOOOO",
    "Shift+R SetKeyScale": "OOOOOOO", "F1 Help": "OOOOOOO", "Shift+S KeyframeTangentMarkingMenu": "O---O--",
    "Alt+< PreviousBluePencilFrame": "O-OOOO-", "Alt+> NextBluePencilFrame": "O-OOOO-",
    "U PaintOperationMarkingMenuPress": "-------", "B ModifyUpperRadiusPress": "O---x--",
    "N ModifyPaintValuePress": "-------", "Alt+F FloodSurfaces": "--x----", "Alt+C ToggleColorFeedback": "-------",
    "Ctrl+Alt+C CopyVertexSkinWeights": "-------", "Ctrl+Alt+V PasteVertexSkinWeights": "-------",
    "Ctrl+. NextSkinPaintMode": "-------", "Ctrl+, PrevSkinPaintMode": "-------",
    "M ModifyDisplacementPress": "----x--", "Alt+R ToggleReflection": "O----x-",
    "Ctrl+Space ToggleFullScreenMode": "OOOOOOO", "Alt+B CycleBackgroundColor": "O------",
    "Ctrl+` SmoothingDisplayToggle": "O------", "~ SmoothingDisplayShowBoth": "O------",
    "Ctrl+~ SmoothProxy": "O------", "PgUp SmoothingLevelIncrease": "Oxxx---",
    "PgDown SmoothingLevelDecrease": "Oxxx---", "` STRSTweakModeOn": "O------", "\\ TogglePanZoomPress": "O------",
    "Alt+X WalkContext_Command": "O------", "Shift+T AssignNewMaterial": "O---x--", "Ctrl+F SearchEngine": "OOxxxOO",
    "Ctrl+Shift+E InsertKeyRotate": "OOOOOOO", "Ctrl+Shift+W InsertKeyTranslate": "OOOOOOO",
    "Ctrl+Shift+R InsertKeyScale": "OOOOOOO", "Alt+I InsertKey": "OOOOOOO",
    "Alt+1 ToggleNurbsCurvesOptionCmd": "O------", "Alt+2 TogglePolygonsOptionCmd": "O------",
    "Alt+4 ToggleImagePlaneOptionCmd": "O------", "Alt+5 ToggleWireframeOnShadedCmd": "O------",
    ") NudgeSelectedKeysForward": "OOOOOOO", "( NudgeSelectedKeysBackward": "OOOOOOO",
    "Alt+T CreateTimeSliderBookmark": "OOOOOOO", "Alt+Shift+T QuickCreateTimeSliderBookmark": "OOOOOOO",
    "| FrameTimeSliderBookmark": "OOOOOOO", '" FrameNextTimeSliderBookmark': "OOOOOOO",
    ": FramePreviousTimeSliderBookmark": "OOOOOOO", "Alt+\\ PlaybackRangeAnimStartEnd": "OOOOOOO",
    "' NextTimeSliderBookmark": "OOOOOOO", "; PreviousTimeSliderBookmark": "OOOOOOO",
}


# rows that follow the rule: Maya's hotkeys are global
BY_THE_RULE = ("F7 SelectMultiComponentMask", "F9 SelectVertexMask", "F10 SelectEdgeMask", "F11 SelectFacetMask",
               "Ctrl+D Duplicate", "H ToggleVisibilityAndKeepSelection", "Ctrl+H HideSelectedObjects",
               "Alt+H HideUnselectedObjects", "Shift+H ShowSelectedObjects", "Ctrl+Shift+H ShowLastHidden",
               "Ctrl+G Group", "S SetKey", "F2 ShowModelingUI", "F3 ShowRiggingUI", "F4 ShowAnimationUI",
               "F5 ShowDynamicsUI", "F6 ShowRenderingUI",
               "Q SelectToolOptionsMarkingMenu", "W TranslateToolWithSnapMarkingMenu",
               "E RotateToolWithSnapMarkingMenu", "R ScaleToolWithSnapMarkingMenu", "1 LowQualityDisplay",
               "2 MediumQualityDisplay", "3 HighQualityDisplay", "X SnapToGridPress", "C SnapToCurvePress",
               "V SnapToPointPress", "Space ShowHotbox", "D EnterEditModePress", "4 DisplayWireframe",
               "7 DisplayLight")
# items: F7 - F11 x 5 keymaps, Duplicate and the visibility keys x 4 (the Outliner has the kit's own), Group / Parent /
# Unparent x 2, Set Key x 4, the menu sets x 3, Q / W / E / R x 5, 1 / 2 / 3 and their numpad keys x 5, X / C / V / D x 5,
# the hotbox x 2, A x 4 (the Outliner has its own), 4 - 7 and their numpad keys x 4, Delete
MADE = 183
# rows of TABLE whose key still does something else, or nothing, over some part of the window: left as they were. View keys
# (F, A over the Outliner, the view history), held keys (J, B, X / C / V with Shift), the UV
# keys (F12 = Render over the bars) and the commands of the Edit, Select and Display menus. The list may only get
# shorter.
OPEN = 111


def _first(keymaps, chain, event):
    """(keymap, operator) of the first item of ``chain`` that a press of ``event`` runs, or None."""
    for name in chain:
        for idname, ev, _props in keymaps.get(name, ()):
            if idname in HYPERGRAPH or ev["type"] != event["type"] or ev.get("value", "PRESS") not in ("PRESS", "ANY"):
                continue
            if ev.get("any") or all(bool(ev.get(k)) == bool(event.get(k)) for k in ("ctrl", "shift", "alt", "oskey")):
                return name, idname
    return None


def table():
    ic, patches, rows = m("keymap.ic_data"), m("keymap.maya_patches"), m("keymap.hotkey_rows")
    keymaps = {name: content["items"] for name, _args, content in patches.apply(ic.generate())}
    out, eaters = {}, {}
    globals_, panel = [], []
    for row in rows.build_rows():
        if row["editable"] and row["check"] and not rows.is_command(row):
            if row["context"] == "global":
                globals_.append(row)
            elif row["context"] == "outlinerPanel":
                panel.append(row["event"])
    # the items made from the hotkeys' keys, in front of their keymaps
    keys = m("keymap.global_keys")
    events = {command: next(r["event"] for r in globals_ if r["command"] == command and r["check"] == home)
              for command, home, _places in keys.EVERYWHERE}
    for km, _space, idname, kind, value, mods, props in keys.places(events, panel):
        keymaps[km] = [((idname, props["command"]), {"type": kind, "value": value, **mods}, None)] + list(keymaps[km])
    for row in globals_:
        name, letters = f"{row['maya_key']} {row['command']}", ""
        for part, chain in CHAINS.items():
            hit = _first(keymaps, chain, row["event"])
            letters += "-" if hit is None else "O" if hit[1] in (
                row["check"][1], (keys.OPERATOR, row["command"])) else "x"
            eaters[name, part] = hit
        out[name] = letters
    return out, eaters


def test_every_global_key_over_every_part():
    got, eaters = table()
    assert len(got) == 179, len(got)
    wrong = [(name, got.get(name), TABLE.get(name), [eaters.get((name, p)) for p in CHAINS])
             for name in sorted(set(got) | set(TABLE)) if got.get(name) != TABLE.get(name)]
    assert not wrong, wrong
    names = {name.split(" ", 1)[1] for name, letters in got.items() if set(letters) == {"O"}}
    assert {name.split(" ", 1)[1] for name in BY_THE_RULE} <= names
    left = [name for name, letters in got.items() if set(letters) != {"O"}]
    assert len(left) == OPEN, (len(left), left)


def _setup():
    import test_issue730_f8_uv_editor as f8
    f8._setup()
    m("keymap").place_global_keys()         # not made by itself without a window
    return m("ui.hotkey_editor"), m("keymap")


def _row(he, command):
    return next(r for r in he.rows() if r["command"] == command and r["editable"] and r["context"] == "global")


def _made(keymap, command):
    """[(keymap, type, ctrl)] of the items made for ``command``."""
    import bpy
    ptrs = {k.as_pointer() for k in keymap.overlay_items("global_keys")}
    return sorted((km.name, k.type, bool(k.ctrl)) for km in bpy.context.window_manager.keyconfigs.addon.keymaps
                  for k in km.keymap_items if k.as_pointer() in ptrs and k.properties.command == command)


FRONT = ["Dopesheet", "Image", "Outliner", "View2D Buttons List"]


def test_the_places_follow_the_key():
    """F8 and Ctrl+D: a key the user gives moves every place, Restore brings them back."""
    import bpy
    he, keymap = _setup()
    ctx = bpy.context
    for command, old, new in (("SelectToggleMode", ("F8", False), ("A", False)),
                              ("Duplicate", ("D", True), ("F17", False))):
        row = _row(he, command)
        where = sorted(FRONT + ["Window", "User Interface", "Graph Editor"])
        # with the kit's key the Outliner's own Ctrl+D item answers there
        first = [n for n in where if n not in ("User Interface", "Graph Editor") and (command != "Duplicate" or n != "Outliner")]
        assert _made(keymap, command) == [(n, *old) for n in first], _made(keymap, command)
        assert he.assign(ctx, row, {"type": new[0]})[0]
        assert _made(keymap, command) == [(n, *new) for n in where], _made(keymap, command)
        assert he.restore(ctx, row)
        assert _made(keymap, command) == [(n, *old) for n in first], _made(keymap, command)
        assert he.unbind(ctx, row)
        assert _made(keymap, command) == []
        assert he.restore(ctx, row)


def test_the_other_items_of_a_hotkey_follow_too():
    import bpy
    he, _keymap = _setup()
    for command, want in (("Duplicate", ["Object Mode", "Armature", "Pose", "Mesh", "Outliner"]),
                          ("Group", ["Object Mode", "Armature", "Pose", "Mesh", "Outliner", "Screen"]),
                          ("ToggleVisibilityAndKeepSelection", ["Object Mode", "Armature", "Pose", "Outliner"]),
                          ("HideSelectedObjects", ["Object Mode", "Armature", "Mesh", "Pose", "Outliner"])):
        row = _row(he, command)
        got = [km.name for km, _k in he.row_items(bpy.context, row)]
        assert got == want, (command, got)
        assert he.assign(bpy.context, row, {"type": "F17"})[0]
        assert {k.type for _km, k in he.row_items(bpy.context, row)} == {"F17"}, command
        assert he.restore(bpy.context, row)


def test_one_key_two_hotkeys_side_by_side():
    """Object/Component on A: the Outliner, the graph editors and the UV Editor keep their own A, and they have it
    back when F8 is Object/Component's key again."""
    import bpy
    he, _keymap = _setup()
    ctx, row = bpy.context, _row(he, "SelectToggleMode")
    frame = next(r for r in he.rows() if r["command"] == "UVEditorFrameAll" and r["editable"])

    def key():
        return [k.type for _km, k in he.row_items(ctx, frame)]
    assert key() == ["A"]
    ok, taken = he.assign(ctx, row, {"type": "A"})
    assert ok and key() == ["A"], (taken, key())
    assert [name for _km, name in taken] == ["SelectAllMarkingMenu"], taken
    assert he.restore(ctx, row) and key() == ["A"]
    # another global hotkey's items over the UV Editor still give their key away
    ok, taken = he.assign(ctx, row, {"type": "F9"})
    vertex = _row(he, "SelectVertexMask")
    assert ok and {k.type for _km, k in he.row_items(ctx, vertex)} == {"NONE"}, taken
    he.restore_all(ctx)


def test_maya_mode_off_takes_the_places_away():
    _he, keymap = _setup()
    assert keymap.overlay_items("global_keys")
    keymap.deactivate()
    try:
        assert not keymap.overlay_items("global_keys")
    finally:
        keymap.activate()
    assert len(keymap.overlay_items("global_keys")) == MADE, len(keymap.overlay_items("global_keys"))

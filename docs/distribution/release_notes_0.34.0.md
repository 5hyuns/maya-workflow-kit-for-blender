# Release notes 0.34.0 (GitHub release)

Text for the GitHub release of v0.34.0. Full list: the 0.34.0 section of `CHANGELOG.md`.

---

**0.34.0 — symmetry in the Joint Tool, vertex keys that follow their vertices, and skin weights and blend shapes that survive mesh edits** (Blender 5.2 LTS and 5.3)

Hello everyone. This version is about keeping your work in place: keys set on vertices, skin weights and blend shapes now
stay right when you go on modeling. The Joint Tool places joints on both sides at once, Blender opens in the workspace
you used last, back faces can be selected again, and the other reports since 0.33.0 are fixed. Thank you for every one of
them.

Install it over 0.33.0 (or 0.8.0 – 0.32.0) as usual; shelves, hotkeys, scenes and the kit's settings are kept.
(Removing the kit before installing deletes them: use Export Settings first.)
Supported: Blender 5.2 LTS and 5.3. Other versions are not tested: the extension still installs on Blender 5.0 and
5.1, but they may have problems. For Blender 4.5 LTS keep using 0.6.2.

## New

- **Joint Tool: Symmetry (#792)**, Off / X-Axis / Y-Axis / Z-Axis in Skeleton > Create Joints (option box): every click also
  places a joint on the other side, and a drag, undo and redo take both.
- **Remember Active Handle After Reselection (#804)** in the Preferences window (Manipulators), like Maya's. On, the handle
  used last stays active when you select something else; off, the centre of the manipulator becomes the active handle again.

## Changed

- **Blender starts in the workspace you used last (#773)**, also one you saved yourself with Windows > Workspaces > Save
  Current Workspace As....

## Fixed

- **Back faces can always be selected (#802)**, by a click and by a marquee, with Backface Culling on or off. 0.33.0 left
  them out of the marquee.
- **The active handle in the UV Editor (#803, #804)** is yellow, at first the centre. After the U or V handle is used, a middle
  drag anywhere goes along it, and another UV selection makes the centre active again.
- **The plane handles of the UV projection manipulator (#805)** lie in the planes they move in, and the manipulator is laid
  out again at every mouse step of a drag.
- **A middle drag on the Time Slider with Auto Key on (#801)** sets no keys.
- **Vertex keys stay with their vertices (#798):** after Delete, Separate, Combine or an edit elsewhere, every vertex keeps its
  own keys (S in Vertex mode). Vertices made from keyed ones by Extrude, Duplicate, Merge, Add Divisions or Bevel move
  along with them, and changing the values of an extrusion later moves the keys too. In 0.33.0 these keys went off.
- **Files with vertex keys saved by an older version (#798)** open with the mesh as it was saved.
- **Set Key (S) with many vertices selected** is fast: 5,000 vertices took up to half a minute, now about a second.
- **Skin weights and blend shapes survive mesh edits:** the new points of Extrude, Smooth, Add Divisions and Remesh get
  weights and blend shape positions from the points they come from. Weights painted after an extrusion stay when you change
  its values, and blend shapes stay after a drag with Connect, Insert Edge Loop or Offset Edge Loop.
- **Freeze Transformations, Center Pivot, Separate and Combine** keep the keys on points and the blend shapes of objects
  that aren't at the origin in place.
- **Target Weld Tool starts in Vertex mode (#799).**
- **The right mouse button in lattice point mode (#800)** opens Maya's marking menu, so Object Mode is there again.
- **Removing the skin of a mesh with weight normalization off** could crash Blender.

## Contributors

No pull requests were merged in this version.

## Thank you

Thank you, truly, to everyone who took the time to report a problem or ask for a feature:

- @skilarmbabcock: the model that changed after saving and opening it again (#798) and a workspace of your own at the start (#773).
- @tunescaped: the Target Weld Tool's component mode (#799) and the way out of lattice point mode (#800).
- @jaystein777: mirrored joints (#792).
- @envwarby: selecting back faces (#802), the active handle of the manipulators (#803, #804) and the UV projection
  manipulator (#805).
- @magtreesc: the keys set by a Time Slider drag (#801).

Please keep telling us what breaks or feels off in real work: an issue or a Discussion post is always welcome, and
every one is read with thanks.

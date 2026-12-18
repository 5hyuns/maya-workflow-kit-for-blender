# Release notes 0.33.0 (GitHub release)

Text for the GitHub release of v0.33.0. Full list: the 0.33.0 section of `CHANGELOG.md`.

---

**0.33.0 — selection handles, hard and soft edge display, Multi-Cut and Quad Draw closer to Maya, and the reports since 0.32.0** (Blender 5.2 LTS and 5.3)

Hello everyone. Almost everything in this version comes from your reports of the last days. Joints inside a mesh can be
picked by a selection handle outside of it, hard and soft edges can be shown on each mesh, the Multi-Cut Tool cuts in
straight lines with points you can move again, and Quad Draw picks, fills and drags like Maya in more cases. Thank you
for every report behind them.

Install it over 0.32.0 (or 0.8.0 – 0.31.0) as usual; shelves, hotkeys, scenes and the kit's settings are kept.
(Removing the kit before installing deletes them: use Export Settings first.)
Supported: Blender 5.2 LTS and 5.3. Other versions are not tested: the extension still installs on Blender 5.0 and
5.1, but they may have problems. For Blender 4.5 LTS keep using 0.6.2.

## New

- **Selection handles (#774):** Display > Transform Display > Selection Handles shows a small cross on each selected joint
  or object. Move it with Selection Handle in the Attribute Editor (Display), for example out of the mesh; a click on
  the cross selects the joint even with a mesh in front.
- **Soft/Hard Edges, Hard Edges (color) and Hard Edges (#790)** in Display > Polygons, kept on each mesh.
- **Soften/Harden Edges by Texture Borders (#783):** hard edges on the UV borders, soft edges everywhere else.
- **Game Exporter: Move to Origin (#770).**
- **Cameras:** Angle of View (#722) and Preferences > Cameras > View Fit > Fit factor (#767).
- **Channel Box CVs (#789):** pick cells by click or drag and type into all of them.
- **Shelf menu (#772):** Load Shelf... and Save All Shelves....
- **Graph Editor, Dope Sheet and Trax Editor (#760):** Shift+Alt+right-drag zooms and Shift+Alt+middle-drag pans along one
  axis.

## Changed

- **Multi-Cut Tool:** straight cuts in the view, points you can drag again, Ctrl+Z through the clicks, and slices that
  start off the mesh.
- **Moving a view that looks through a camera is no undo step (#775):** Ctrl+Z takes back your last edit and the camera stays.
- **Select, Lasso and Paint Selection are one tool in the 3D View and the UV Editor (#786)**, and Q no longer goes round
  several tools.
- **`=` / `-` double and halve the manipulator size (#777)**, without the former limit.
- **New Scene (#773)** keeps your workspace and the grid's numbers; scenes in metres start in front of a new cube.
- **Ctrl+1 with nothing selected** isolates an empty view (#772).

## Fixed

- **Quad Draw (#769, #775, #776):** Shift+click fills the four points nearest the mouse, vertices a little below the live
  surface can be picked and welded, Soft Selection works on vertex drags, and component mode stays solid.
- **Multi-Cut, Insert Edge Loop and Offset Edge Loop cut the loop the preview shows (#791).**
- **Triangulate splits only the selected faces (#778).**
- **UV Editor:** Rotate turns the UVs at once (#784); projections make the projected faces one shell (#779).
- **Selection:** faces behind others in X-ray (#780), marquee with Backface Culling (#787), the stray thick edge beside a
  picked face (#781), and the object / component toggle that needed two presses (#782).
- **X and J snapping in the front, side and top views (#718)** uses the grid's finest lines at every zoom.
- **Joint, IK Handle, curve and distance tools end when you pick another tool (#768).**
- **Import / Export file list follows Files of type (#788).**
- **Windows no longer leave or flash console panels (#771, #785).**
- **Multisample Anti-aliasing smooths the grid lines (#726).**
- **Alt+right-drag** no longer rescales panels or throws the cursor across the view (#772).

## Contributors

No pull requests were merged in this version.

## Thank you

Thank you, truly. Every fix in this version started with someone who took the time to report a problem or ask for a
feature:

- @skilarmbabcock: Quad Draw picking, Soft Selection and undo through a camera (#775), component mode not staying solid
  (#776), the manipulator size (#777), the grid and new scenes (#773), the Import / Export file list (#788) and picking
  CVs in the Channel Box (#789).
- @envwarby: the component toggle (#782), the stray thick edge (#781), panels flashing up (#785), the selection tools in
  the UV Editor (#786) and selecting backfaces (#787).
- @tunescaped: UV shells after projections (#779), hard edges by UV borders (#783), UV rotation (#784) and Multi-Cut cutting
  the wrong surface (#791).
- @a183508996-coder: Isolate Select, the Alt+right-drag zoom and saving shelves (#772).
- @AlEuf01: selection handles for joints (#774).
- @kamesama-zh: the soft and hard edge display (#790).
- @flynamaster15-MU: Shift+click in Quad Draw (#769).
- @Nichosen: Triangulate on selected faces (#778).
- @JinxSwe: selecting in the side view (#780).
- @psokk: Move to Origin in the Game Exporter (#770) and snapping in the front, side and top views (#718).
- @jadelion-creator: console panels from the shelf icons (#771).
- @gsvetlin-beep: the Fit factor (#767).
- @cybbxp: zooming along one axis in the Graph Editor (#760).
- @Zhadowcode99: ending the Joint Tool (#768).
- @loganklausmusic: smooth grid lines (#726).
- @brandontan248-collab: Angle of View (#722).

Please keep telling us what breaks or feels off in real work: an issue or a Discussion post is always welcome, and
every one is read with thanks.

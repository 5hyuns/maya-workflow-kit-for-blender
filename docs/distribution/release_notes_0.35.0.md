# Release notes 0.35.0 (GitHub release)

Text for the GitHub release of v0.35.0. Full list: the 0.35.0 section of `CHANGELOG.md`.

---

**0.35.0 — one Maya command, one result: the menu, the hotkey, the shelf, the marking menu, the Channel Box and the script commands now agree** (Blender 5.2 LTS and 5.3)

Hello everyone. In earlier versions the same Maya command could give a slightly different result depending on where you
started it: the menu, its hotkey, a shelf button, a marking menu, the Channel Box, the Attribute Editor or a script
command. In this version each of those commands has one rule that every way in goes through, and many results were
brought closer to Maya's: selection and manipulator drags, mesh tools, UVs, deformers, joints and IK, keys and the Graph
Editor, option boxes. The reports since 0.34.0 are fixed too. Thank you for every one of them.

Install it over 0.34.0 (or 0.8.0 – 0.33.0) as usual; shelves, hotkeys, scenes and the kit's settings are kept.
(Removing the kit before installing deletes them: use Export Settings first.)
Supported: Blender 5.2 LTS and 5.3. Other versions are not tested: the extension still installs on Blender 5.0 and
5.1, but they may have problems. For Blender 4.5 LTS keep using 0.6.2.

## One rule for every way in

- **Set Key, Delete Keys, Auto Key, copy and paste of keys, Snap / Scale Keys and Convert to Key** give the same keys from
  S, the Key menu, the Channel Box, the Time Slider, the Graph Editor, the Dope Sheet and the script commands. Set Key
  with objects and joints selected together keys every one of them (#1035).
- **Select All / Inverse / Deselect All, Select Hierarchy, rename, Group and Parent, sets and constraints** follow one
  rule from the menus, the marking menus, the Outliner, the Channel Box and the script commands.
- **Option box values count wherever a command starts** (#982, #985): the menu, the hotkey, the shelf and the marking
  menu all use the values saved in the option window, which now stays open like Maya's (#875).
- **The Channel Box, the Attribute Editor and the script commands** read and write the same values for joints, deformer
  nodes, shapes and creation nodes (#942, #947, #949, #987, #991).

## Closer to Maya

- **Selection and manipulators:** Shift+click (#1006), Move and Rotate drags (#1007, #1034), plane handles, Soft Select
  radius with B, clicking overlapping meshes, Step Snap (#930 – #936), Center Pivot in component mode (#1013), Tumble
  (#1014), Edit Pivot snapping (#872).
- **Modeling:** Separate, Combine, Duplicate and Extract (#971, #988, #989), Extrude (#1000), Connect, Quad Draw fill
  (#1018), Detach (#1024), Triangulate and Cleanup (#1023, #1032), Flip and Symmetrize (#1031), Conform and Reverse
  (#1001), Unsmooth (#1025), the edge order of polygon planes and spheres (#1033), Smooth Mesh Preview wire (#946, #801).
- **UVs:** Planar (#1030), Frame All / Frame Selection, Grow / Shrink and Convert Selection (#996, #1009, #997), 3D Cut and
  Sew and Unfold (#998, #999), and the UV projection manipulator follows the mouse during a drag (#805).
- **Deformers:** one deformer node on several objects (#938, #940), lattices (#951, #959, #973), cluster and softMod
  Envelope (#948), Wire, Sculpt, Wrap, ShrinkWrap and Proximity Wrap (#937), Reorder Deformers (#961).
- **Joints and IK:** Rotate Order and Rotate / Scale in the joint's own axes (#965, #966), a child joint's Translate
  (#979), Orient Joint (#970, #975), Mirror Joints (#967, #976, #980), Unparent, Insert Joint and Reroot (#969, #977,
  #978), hidden joints (#981, #984), RP IK handles on four joints or more (#1029), Joint Rotate curves in the Graph
  Editor (#1028), Set Driven Key (#964, #1015, #1027), skin weights (#1004, #1016).
- **Animation:** Nudge and moving keys (#1010), whole-frame key moves in the Dope Sheet, Next / Previous Key and Frame
  (#993, #994), Time Slider range Delete (#995), locked channels in Convert and Bake (#1011), Visibility keys (#983,
  #1012), Playblast (#986, #990, #1020).
- **Display and windows:** Display > Grid (#1002), the panel Show menu (#1021), Show Last Hidden (#1019), the shelf
  double-click (#1026).

## Fixed

- **Last selected edge** (#880), the **viewport speed with a live Duplicate Face or Extrude node** (#972), **Grid Options
  saved by older versions** (#935), and the other problems listed in the CHANGELOG.

## When you upgrade from 0.34.0

Some results change on purpose when a 0.34.0 scene is opened, so that it matches Maya:
- A parentConstraint with two targets and Maintain Offset moves to the weighted average of its targets.
- A connected child joint with Translate keys is disconnected and moves with its keys.
- Lattices use Linear interpolation, and points outside a lattice are left alone.
- Option box values are now used by the hotkeys, shelf buttons and marking menus too, not only by the menu.

## When going back to 0.34.0

Scenes and settings saved with 0.35.0 open in 0.34.0 without errors, and points, joints and keys are where they were
saved. What does not carry over:
- RP IK chains of four joints or more don't follow their handle in 0.34.0 (they stay in the saved pose).
- A shrinkWrap, and a cluster / softMod with an Envelope, made in 0.35.0 still deform but are not shown as nodes in
  the 0.34.0 Channel Box.
- Constraints made by script commands keep working, but 0.34.0's script queries don't find them.
- Keys on creation-node attributes (polyCube1 Width and the like) don't rebuild the shape in 0.34.0.
- Sets holding joints show no joint members in 0.34.0.
- A child joint that 0.35.0 disconnected stays disconnected.
- Option box values of commands new to option boxes in 0.35.0, and the Scale tool's Step, are not in 0.34.0. If you
  never changed "Option Boxes in Floating Windows", 0.34.0 opens option boxes as dialogs again. Keys you changed for UV
  Flip / Normalize or the Paint Selection Tool may have to be set again.

## Known differences from Maya

These still differ and are planned for later versions:
- Soft Select falloff curve (Blender's falloff shapes only), Unfold rotates a flat shell slightly differently, Move UV
  Shell by drag, Space tap timing, Outliner middle-drag, pre-selection highlight.
- RP IK with targets far out of reach or folded very tight, and SC IK on four joints or more.
- Joint Rotate curves of joints with Mirror Behavior, negative axes or mixed orientations.
- Smooth Linear with odd divisions above 1, Triangulate of almost regular polygons, Mirror with a scale pivot, Conform
  without a live surface, Make Hole, Bevel with 3 segments or more, Quad Draw on points sunk deep into the surface.
- Shortest Edge Path when several paths have the same length; Backface Culling as a mesh attribute.
- The Channel Box Translate of a parent-constrained object (#1037), and the Scale of a nonlinear deformer handle in a
  centimetre scene (#1038).

## Contributors

No pull requests were merged in this version.

## Thank you

Thank you, truly, to everyone who took the time to report a problem or ask for a feature:

- @envwarby: the UV projection manipulator during a drag (#805), Edit Pivot snapping (#872), option windows that stay
  open (#875) and the Tool Settings window (#873).
- @Kill-butterfly: Grid Options saved by older versions (#935), Separate on duplicated faces (#971) and the viewport speed
  with a live Duplicate Face node (#972).
- @Lee-git-555: the last selected edge (#880).
- @huacho85: joints hidden in Pose Mode (#981).
- @magtreesc: the Smooth Mesh Preview wire (#801).

Please keep telling us what breaks or feels off in real work: an issue or a Discussion post is always welcome, and
every one is read with thanks.

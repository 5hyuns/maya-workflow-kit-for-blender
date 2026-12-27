# Release notes 0.35.1 (GitHub release)

Text for the GitHub release of v0.35.1. Full list: the 0.35.1 section of `CHANGELOG.md`.

---

**0.35.1 — Graph Editor Shift selection, Set Key on joints in skeleton Edit mode, script commands on joints, and the reports since 0.35.0** (Blender 5.2 LTS and 5.3)

Hello everyone. This version fixes the reports that came in after 0.35.0 and the differences we found while checking
them: Shift selection in the Graph Editor's channel list and on tangent handles, Set Key on a joint picked in skeleton
Edit mode, the script commands and the Status Line fields on joints, the values a constrained object shows, and files
opened without their window layout. Nothing new was added. Thank you for every report behind them.

Install it over 0.35.0 (or 0.8.0 – 0.34.0) as usual; shelves, hotkeys, scenes and the kit's settings are kept.
(Removing the kit before installing deletes them: use Export Settings first.)
Supported: Blender 5.2 LTS and 5.3. Other versions are not tested: the extension still installs on Blender 5.0 and
5.1, but they may have problems. For Blender 4.5 LTS keep using 0.6.2.

## Graph Editor

- **Channel list (#1039):** Shift + click and Ctrl + Shift + click add every row between the clicked row and the
  nearest row already picked, like Maya. Rows picked before stay picked, a node row inside the range is picked with
  all its curves, and with no row picked only the clicked row is picked.
- **Tangent handles (#1040):** two tangent handles are picked and dragged together the way Maya does it. With View >
  Tangents > On Active Keys, select the keys and Shift + click each key's handle; one middle drag with the Move Keys
  tool then turns the picked tangents. With View > Tangents > Always, click one handle and Shift + click another.
  Shift + click on a picked handle changes nothing.

## Keys and joints

- **Set Key in skeleton Edit mode:** S, Shift+W / E / R, Key > Set Key and its Translate / Rotate / Scale items, the
  shelf button, the Channel Box's Key Selected and Key All Keyable and the script command `setKeyframe` key the
  picked joint there, like Maya, with the same channels as in Pose mode. The Time Slider and the other key commands
  (Cut, Copy, Paste, Delete, Breakdown, Mute) work on the same joints in that mode.
- **Script commands on joints:** `move`, `rotate`, `scale`, `xform -t` / `-ro` / `-s` and `rename` take a joint, named
  or picked. In skeleton Edit mode `setAttr`, `move` and `xform -t` on a joint's Translate move the joint itself and
  the joints below it, and `getAttr` reads the value back.
- **Status Line fields on joints:** a Move value moves a child joint that sat on its parent's end, and in skeleton
  Edit mode the Move values and Rename work on the picked joint.
- **Script command setKeyframe:** a key set with `-time` or `-value` gets the same tangents as a key set with S, and
  on a quaternion node a Rotate key set at another time keeps the other two axes as the curves have them there.

## Channel Box, Attribute Editor and deformers

- **A constrained object (#1037):** Translate, Rotate and Scale of an object a constraint drives show the value the
  constraint gives it, the same value `getAttr` returns.
- **Nonlinear deformer handle (#1038):** the handle's Scale in the Channel Box and `getAttr` is the largest half-width
  of the object in scene units, like Maya, also in a centimetre scene. A handle made with an older version keeps its
  value.
- **Attribute Editor tab of a cache modifier (#1041):** the tab of an imported Alembic / USD cache has the cache file
  with its path, a button that reads the file again, and Object Path as a search over the objects in the file, as
  Blender's own modifier panel has them.

## Files, menus and Preferences

- **Hidden parents in files made in Blender:** a parent that is already hidden when a file is opened, appended or
  linked, or when Maya mode is turned on, no longer hides its children. A hidden parent hides everything below it
  only when it was hidden in the kit. Objects hidden with the kit in a file saved by versions 0.4.0 to 0.35.0 stay
  hidden together with their children until the parent is shown once.
- **Opening a file without its window layout:** with Load UI off, the Maya layout keeps its Status Line and Shelf
  (they turned into empty Image Editors).
- **Hotkeys:** a command run by its hotkey leaves its menu item's undo name ("Undo: Set Key on Translate" for Shift+W)
  and Echo All Commands writes the command for a key too.
- **Menu items whose name holds a slash** (Display > Toggle Show/Hide, Edit Mesh > Delete Edge/Vertex ...) keep the
  whole name in the undo text, in Edit > Repeat, in the option window, on a shelf button and in the Marking Menu
  Editor.
- **Preferences > UI Elements (#1042):** Tool Box is a check box with its label beside it, like the rows around it,
  and the page lists the Tool Settings Tab preference.
- **Status Line rename with several objects picked:** a shape no longer gets a `.001` name.

## Known differences from Maya

The differences listed in the 0.35.0 notes still apply, except the two fixed here (#1037 reading, #1038). The areas
this version touched still differ from Maya in these ways, planned for later versions:

- **Hotkeys and G:** other hotkeys still stay in G / Edit > Repeat (S, then G sets the key again); in Maya a command
  run by its hotkey is not repeated by G, with few exceptions such as Extrude. Menu items that only select or change
  the mode are not repeated by G in the kit; Maya repeats them. The keys for Next / Previous Frame, Key and Bookmark, the Frame in All
  Views keys and Copy Vertex Weights don't leave the same undo step as their menu items, and the keys for Spin Edge
  Forward / Backward, Copy and Play Range Start leave no menu item name or echo.
- **Undo in skeleton Edit mode on Blender 5.2:** when the skeleton already has keys, Z right after a Set Key there
  leaves the new keys, and the next Z takes them away together with the step before. On Blender 5.3 each Z takes one
  step back.
- **Keys:** Set Key on Translate / Rotate / Scale keys only keyable channels, where Maya also
  keys a hidden or nonkeyable one; Cut Keys and Delete Keys also remove the keys of nonkeyable channels; a keyed
  joint moved in skeleton Edit mode takes its keys with it, and Auto Key sets no key there.
- **setKeyframe and animation layers:** `setKeyframe -time` / `-value` on a node in animation layers is refused; a
  Visibility key on a layer is not stepped; right after `cutKey`, `getAttr` reads the old value until the next update.
- **Relative rotation of joints:** `rotate -r`, `xform -r -ro` and a relative Rotate value in the Status Line add to
  each Rotate channel; Maya turns the joint about its parent's axes, which gives the same result only for the
  outermost axis. `-os` is accepted but does not change the result, and `xform -ws -ro` writes the channel values.
- **Rename with several nodes picked:** the Status Line gives the typed name to the last picked object and numbers the
  others by name; Maya gives it to the first picked one and numbers the rest in the order they were picked. The
  script command `rename` with no node name may pick a different one of them than Maya does.
- **Hidden nodes in the selection:** the Status Line values and Rename change only the visible picked
  nodes; Maya changes the hidden ones too.
- **Typing a value on a constrained channel (#1037):** `setAttr` gives an error and the other fields write the
  object's own value under the constraint; Maya takes the value everywhere and the constraint wins at the next
  update. A constrained joint still shows its own value, and S on a constrained object makes no blend node.
- **Shift selection in other lists:** the Outliner still uses a range from the first clicked row, and Ctrl + Shift +
  click in the Dope Sheet's list picks a row's children; Maya uses the Graph Editor's rule there too. In the Graph
  Editor, Shift + click on the curve between two keys differs.

## Contributors

No pull requests were merged in this version.

## Thank you

Thank you, truly, to everyone who took the time to report a problem or ask for a feature:

- @AlEuf01: Shift selection in the Graph Editor's channel list (#1039) and Shift selection of tangent handles (#1040).
- @leo2ard: the Attribute Editor tab of a cache modifier (#1041).
- @envwarby: the Tool Box row in Preferences > UI Elements (#1042).

Please keep telling us what breaks or feels off in real work: an issue or a Discussion post is always welcome, and
every one is read with thanks.

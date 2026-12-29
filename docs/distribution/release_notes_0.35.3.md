# Release notes 0.35.3 (GitHub release)

Text for the GitHub release of v0.35.3. Full list: the 0.35.3 section of `CHANGELOG.md`.

---

**0.35.3 — Auto Key keys every channel again, three freezes fixed, and G, Undo, the Outliner and constraints closer to Maya** (Blender 5.2 LTS and 5.3)

Hello everyone. Please update to this version: it fixes problems that could lose your work. With Auto Key on and
several channels changed together, only the first one got a key, and three commands could freeze Blender on some meshes
and curves. The rest makes commands you already have behave more like Maya, so a few habits change: read "What your
hands will notice" below.

Install it over 0.35.1 (or 0.8.0 – 0.35.0) as usual; shelves, hotkeys, scenes and the kit's settings are kept.
(Removing the kit before installing deletes them: use Export Settings first.)
Supported: Blender 5.2 LTS and 5.3. Other versions are not tested: the extension still installs on Blender 5.0 and
5.1, but they may have problems. For Blender 4.5 LTS keep using 0.6.2.

## Lost keys, freezes and errors

- **Auto Key with several channels:** type or drag a value on several channels picked in the Channel Box, and every one
  of them that already has keys now gets a key. Since 0.35.0 only the first one did, and the others went back to their
  old values at the next frame change. The same goes for several joints of one skeleton moved, rotated or scaled with a
  script command.
- **Middle drag in the view on Channel Box channels:** with Auto Key on, the keys are set when the drag ends, so one
  Undo takes back the whole drag. A drag cancelled with Esc or the right button leaves no keys.
- **Shift + double-click between two components (#1044):** picking an edge or a vertex and then Shift + double-clicking
  a second one could freeze Blender on some meshes with a hole or an open border. With faces it could happen where
  three or more faces share an edge. It now always finishes.
- **Offset Edge Loop and Offset Curve** no longer freeze: the first on some meshes where three or more faces share an
  edge, the second on some closed curves with thickness (Bevel or Extrude) or a fill. Such a curve now gives the same
  offset as the plain curve.
- **Moving a group after rotating it (#1045):** with Locators hidden, the second drag could stop with an error or go on
  with the axis of the drag before it. Each drag now starts fresh.
- **Shift + click on a manipulator handle** that lies over a vertex, edge or face no longer leaves a hidden
  zero-length extrusion in the mesh.
- **Delete after opening another file** no longer takes along a hidden object that has the name of one you picked in
  the file before. It could when objects of the same names were selected in both files.

## What your hands will notice

- **G after a hotkey:** G repeats the last command you ran from a menu, shelf, marking menu, hotbox or panel, not the
  one you ran with a hotkey. Extrude is the exception: Ctrl+E, then G extrudes again. The Status Line, Time Slider step
  and key buttons and the Graph Editor's tangent buttons leave G alone too, so G after the Save button no longer saves
  again. G now also repeats a mesh command picked from the main menu on a whole object.
- **Undo and time:** stepping frames or keys, clicking or dragging in the Time Slider, typing a frame and playing are
  one undo entry together, and Undo takes you back to the time you started from.
- **Esc while playing** stops on the current frame. Before, it went back to where the playback started; now one Undo
  does that.
- **Outliner:** Shift + click adds the rows up to the nearest picked row and keeps what was picked. A Shift drag adds
  rows, a Ctrl drag changes only the row you pressed. Rows inside an expanded set work like any other row, and a
  Shift range can hold sets and objects.
- **To Edge Ring and Split** leaves only the new loop selected, and with several edges selected it splits one ring and
  says so in the Help Line.
- **Submenu Return Ring** (an option of the marking menus) is smaller and bolder, and shows the buttons of the menu it
  goes back to.

## Keys

- **Channels shown grey in the Channel Box or hidden from it:** Cut, Copy, Delete, Snap and Scale Keys leave their keys
  alone, from the Key menu and in the Time Slider. To take them, pick the channel's row in the Channel Box and use
  Delete Selected. Shift+W / E / R do the opposite: they key all three channels, also a grey or hidden one
  (a locked one not).
- **A value you set without a key stays:** when you cut, delete or paste keys on another channel of the object, the
  value no longer jumps back to its curve. It does when the time changes.
- **Paste in the Time Slider with a range picked** fits the copied keys into that range and replaces the keys there.
- **Channels with a driver:** on an object, a channel that has keys and a working driver no longer gets a key when you
  change another channel, nor when you move the object in the view, paste a value, set it in the Attribute Editor or
  use `move`, `rotate`, `scale` or `xform`: the driver keeps deciding. A value typed on that channel in the Channel Box
  still sets a key, and a joint's channel can still get one when another channel changes.

## Constraints, joints and rotation

- **Constrained channels with keys:** with Auto Key on, a value typed, dragged or given by a script on a constrained
  Translate or Rotate channel that had keys before the constraint is keyed, and `+=1` or a drag starts from the value
  the channel shows. `setAttr` no longer stops with an error on a constrained or Set Driven Key channel.
- **Joints:** the Channel Box and the Attribute Editor show the value a constraint gives a joint, and the solved Rotate
  of the joints an IK handle turns.
- **Relative rotation** (`rotate -r`, `xform -r -ro` and Relative in the Status Line) turns the object or joint instead
  of adding to each Rotate number. `xform -ws -ro` sets the rotation in the world, also under a turned parent.

## Renaming and the Status Line

- With several nodes picked, the first one you picked takes the typed name and the others are numbered in the order you
  picked them. A node under a parent gets a number too (box1).
- The Status Line field refuses text that is not a name, such as `box#` or `my-box`, and renames nothing.
- The Status Line values and Rename also change picked nodes that are hidden.
- The script command `rename` with several nodes picked and no name given renames only the first pick.

## Known differences from Maya

The differences listed in the 0.35.0 notes still apply, except the two fixed in 0.35.1 (#1037 reading, #1038). The
areas this version touched still differ from Maya mainly in these ways, planned for later versions:

- **G:** menu items that only select or change the mode are not repeated by G; Maya repeats them. After opening a file
  or making a new scene, G repeats only a Create menu command that makes something new (a sphere); after any other
  command there is nothing to repeat, where Maya also repeats Delete or opens the Open window again.
- **Undo while playing:** Undo stops the playback; Maya keeps playing. The undo entry of a Time Slider button, of a
  frame typed there and of Esc has another name than in Maya.
- **Undo in skeleton Edit mode on Blender 5.2:** when the skeleton already has keys, Z right after a Set Key there
  leaves the new keys, and the next Z takes them away together with the step before. On Blender 5.3 each Z takes one
  step back.
- **Keys:** a keyed joint moved in skeleton Edit mode takes its keys with it, and Auto Key sets no key there.
  `setKeyframe -time` / `-value` on a node in animation layers is refused, and a Visibility key on a layer is not
  stepped. With Start/End, the Paste Keys options Replace and Insert also paste the keys that land after the End time,
  and one curve pasted in the Dope Sheet goes to the object's other curves as well.
- **Constrained channels:** without keys, a value given to a constrained channel goes under the constraint and the
  channel keeps showing the constraint's value; Maya shows the value you gave. With keys, Maya shows the new value
  until the time changes; the kit shows the constraint's at once. An object keyed after it was constrained keeps
  following the constraint; in Maya the keys win. The Move, Rotate and Scale tools in the view, and S, work on the
  object's own value under the constraint.
- **Rotation:** `rotate -r` on an object that a parent constraint holds to a turned target turns it about the target's
  axes. Status Line rotation fields are applied one by one as you leave each field.
- **IK:** a Rotate value other than the shown one, given to a joint an IK handle turns, moves the chain's end off the
  handle until the handle moves.
- **Rename:** Blender keeps one name per object in a file and one per joint in a skeleton, so a name used under another
  parent still gets a number in most places. Several joints of one skeleton are renamed in the skeleton's order, and
  with a joint and an object picked together only the joint is renamed.
- **Sets:** with objects and a set picked, Delete removes the objects and leaves the set; Maya deletes the set too.
- **Outliner:** joints and objects can't be picked together, so a joint row in a range with other rows picks its whole
  skeleton. A Shift range over set rows passes over the two default sets.
- **Shift selection in other lists:** in the Dope Sheet's list the range starts at the row clicked last and replaces
  the rows picked before; Maya uses the Graph Editor's rule there too. In the Graph Editor, Shift + click on the curve
  between two keys differs.

## Contributors

- @yonge123: the new look of the Submenu Return Ring, and Ring Split leaving only the new loop selected (both from pull
  request #916; the other changes proposed there are not in this version).
- @Hsws9999: the code of the Shift + double-click fix, proposed in issue #1044.

## Thank you

Thank you, truly, to everyone who took the time to report a problem or ask for a feature:

- @Hsws9999: the freeze on Shift + double-click between two edges, vertices or faces (#1044), with a small example that
  shows it, the cause and a fix that works.
- @TARIUM17: the error when a group is moved after rotating it (#1045).
- @Razen5: a pull request with a fix for the same error (#1046), which found the right cause. Our own fix was already
  finished when it came in, so that one is used.

Please keep telling us what breaks or feels off in real work: an issue or a Discussion post is always welcome, and
every one is read with thanks.

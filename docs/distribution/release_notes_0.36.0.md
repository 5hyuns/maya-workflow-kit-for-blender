# Release notes 0.36.0 (GitHub release)

Text for the GitHub release of v0.36.0. Full list: the 0.36.0 section of `CHANGELOG.md`.

---

**0.36.0 — hotkeys work wherever the mouse is, vertex keys survive edits and Undo, and pasted keys, Harden Edge and Cluster follow Maya** (Blender 5.2 LTS and 5.3)

Hello everyone. Please update to this version if you key vertices, use Auto Key or export animation: it fixes problems
that could break a mesh, set keys you did not ask for or close Blender. The rest makes commands you already have behave
more like Maya, so a few habits change: read "What your hands will notice" below.

Install it over 0.35.3 (or 0.8.0 – 0.35.1) as usual; shelves, hotkeys, scenes and the kit's settings are kept.
(Removing the kit before installing deletes them: use Export Settings first.)
Supported: Blender 5.2 LTS and 5.3. Other versions are not tested: the extension still installs on Blender 5.0 and
5.1, but they may have problems. For Blender 4.5 LTS keep using 0.6.2.

## Lost work and crashes

- **Vertex keys (#798):** deleting, merging or adding vertices of a mesh with vertex keys, and undoing it, puts every
  key back on its own vertex. Before, playing could break the mesh, the keys could go, or Blender closed. It also holds
  for changes made while the kit is switched to Blender, for keys on the object and its vertices together, and for two
  meshes that play the same keys.
- **Auto Key:** a value changed by hand while Auto Key was off got a key by itself after a render or an Alembic or USD
  export. It gets none now.
- **Renders and exports of deformers:** Twist, Bend, Squash, Flare, Sine and Wave on a surface or a lattice, Wire and
  Sculpt on a curve, a moving Lattice, Local Influence keys and the Interp Type of a constraint had the shape of the
  frame you started from. Every frame has its own shape now.
- **Script Editor:** letters typed with the mouse over the history no longer set keys or parent objects.

## What your hands will notice

- **Hotkeys wherever the mouse is (#1048):** Object/Component, the component keys, Duplicate, Group, Set Key, hide and
  show, the menu sets, the tool keys, 1 2 3, the held keys X C V D, the hotbox and Delete work over the Outliner, the
  Channel Box, the Time Slider, the Shelf and the menu bars too, with your own keys as well. Over the Graph Editor and
  the Dope Sheet a key you gave to Object/Component, Duplicate, Group, Set Key or hide and show wins over the editor's
  own: with Object/Component on A, A switches the mode there. The Graph, Node and UV Editors keep their tool keys,
  Space and Delete. **Delete with the mouse over the Channel Box or the Shelf now deletes the selected objects.** Over
  the Outliner, E is the Rotate tool.
- **Pasting keys (#1028):** in the Graph Editor and the Dope Sheet the keys go back onto the channels they came from,
  onto the nodes you picked since, or, when you selected keys since the copy, onto the curves of those keys only.
  Several nodes each take their own keys back. A joint's keys arrive with the values the Channel Box shows. A locked
  channel without keys takes none. In the Dope Sheet, Cut copies Grease Pencil frames and leaves them in place: cut out
  of a layer completely, they could not be pasted back.
- **The keys you selected stay selected** after S, Shift+W / E / R, Auto Key and the other commands that set keys; the
  new keys are not selected any more. Delete, a tangent or a drag right after S acts on the keys you picked. A paste in
  the Graph Editor or the Dope Sheet and the key tools select the new keys only. With no key selected, Delete, Ctrl+C
  and the key drags there say "No keys selected". **The Delete, Cut, Copy and Scale Keys option windows act on every key
  of the selected objects in their Time Range when no key is selected, now also right after S.**
- **Delete Keys and Cut Keys with From Channel Box (#1059):** with no channel picked in the Channel Box they delete
  nothing and say so; before, every key of the selected objects went.
- **Harden Edge (#1047)** turns every edge hard, also between flat faces. **Soften/Harden Edges** turns an edge bent by
  exactly the angle hard: at the starting angle of 30 that is a 12-sided cylinder; 30.01 keeps it soft. The border of
  an open mesh stays hard. All three act on hidden objects that are selected.
- **Warnings and errors** of a command show in the Help Line from every menu, shelf button and marking menu, not only
  from its key, and an error no longer opens a box at the pointer that takes your next click.
- **Freeze Transformations with nothing selected** is an Error, like in Maya: a script that runs it then stops there.
- **Marking menus:** a rest exactly on a diagonal opens the submenu there (found while looking at pull request #916).
- **Cluster (#948):** Envelope between 0 and 1 swings the points round a turned handle instead of along a straight
  line, and takes -2 to 2 on curves, surfaces and lattices. Moving the pivot of the handle leaves the points in place,
  unless Envelope or a weight is not 1 and the handle was already turned or scaled.

## Windows and menus

- **Torn-off menus (#1049)** open where the menu is, at the full height of their content, and tearing one off again
  leaves one window. Option windows open at full size from a small view of the four view layout.
- **Heads Up Display (#1050):** Object Details and Select Details are grey and say why; they only switched the same
  statistics as Poly Count.
- **Reset Transformations** after a moved pivot puts the points back where they were.

## Known differences from Maya

- **Delete with a joint and an object selected together (#1074)** still removes the whole skeleton when the joint was
  clicked first, and leaves the object when the joint was clicked last. Delete them one after the other; one Undo
  brings everything back.
- **RP IK in an animation render:** a chain with a moving Pole Vector target or a keyed Twist, and long chains, can come
  out bent the wrong way in the rendered frames (the view and Playblast are right; earlier versions did the same).
  Select the joints and run Key > Bake Simulation before the render; when Ik Blend has keys, delete the IK handle after
  the bake.
- **Joint rotation in the Graph Editor (#1028):** the curves of a joint off the world axes still show their values on
  another channel or sign than the Channel Box. Copy, paste and the Channel Box are right.
- **Pasting keys:** picking the same nodes again in another order gives each its own keys; Maya swaps them. With no key
  selected, Maya's Graph Editor pastes onto every node it shows, the kit onto the copied or picked ones. Pasted onto
  channels of other names, the curves are filled in the order of the list, not in the order you picked them.
- **In the Graph Editor, Edit > Delete, Cut and Copy with no key selected** say "No keys selected"; Maya takes every key shown.
- **Vertex keys:** two meshes that play the same keys: when the vertices of one change, its keys go off (the Command
  Line says so) until you undo or key it again. An Action you then detach from it yourself can come back with a later
  Undo. Playing a mesh with very many keyed vertices can close Blender 5.2, also without the kit; 5.3 does not.
- **Cluster on a curve, surface or lattice:** with Envelope below 0, above 1, or not 1 while the handle is turned, the
  points need Maya mode on.
- **Selected keys stay selected when you pick another object (#1053);** Maya clears them. Keys left selected on an object
  also take a paste, and so do the keys an import or another add-on made and left selected. Click the curves you want
  before pasting.
- **Global hotkeys:** with a Text Editor docked in the main window, letters go to the text only while the mouse is over
  it. Frame Selected (F) over the Outliner stays the Outliner's own.
- **Soften Edge:** two borders merged into one edge afterwards give a hard edge: run it once more.
- **A long still render:** on an object with a kit deformer, a value not keyed yet shows as its key's value until the
  render ends, and S keys that value meanwhile; then it comes back. A value changed again during a render with motion
  blur can go back to the one before it: key it.
- **An Alembic or USD export from its window:** a keyed value changed by hand and not keyed yet can be back at its
  key's value when the export ends. The file has the keys' values either way.

## Contributors

No pull request was merged in this version.

## Thank you

Thank you, truly, to everyone who took the time to report a problem or ask for a feature:

- @envwarby: Harden Edge on flat neighbours (#1047), hotkeys away from the 3D View, with a clear account of how Maya
  weighs your own keys against an editor's (#1048), torn-off menus (#1049) and the Heads Up Display items (#1050).
- @yonge123: pull request #916, which led to a closer look at how submenus open (a rest exactly on a diagonal).
- @skilarmbabcock: the mesh that broke with vertex keys (#798), and the patience to come back and test again.

Please keep telling us what breaks or feels off in real work: an issue or a Discussion post is always welcome, and
every one is read with thanks.

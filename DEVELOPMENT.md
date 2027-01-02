# Development

How the kit is put together and how a change goes in. [CONTRIBUTING.md](CONTRIBUTING.md) still holds: a report or
a pull request needs none of this. This page is for whoever fits a change into the code.

The extension's id is `allset` (package `src/allset/`, operators `allset.<name>`, classes `ALLSET_*`). Supported
Blender versions: 5.2 LTS and 5.3; every test and release check runs on both.

## 1. Scope: what has to be like Maya

Operation the Maya way, computation by Blender. Three layers:

1. **Hands**: hotkeys, marking menus, manipulators, selection, menu positions, window layout, the order of steps.
   The same as Maya.
2. **Results** of modeling, UV, animation and rigging commands: point positions, UVs, keys, tangents, weights. The
   same as Maya's result.
3. **Shaders, renderers, simulation, light physics** and render-related start values: Blender's own. The kit gives
   only the Maya menu entry, the Attribute Editor tab layout and the texture-connection steps.

When unsure: would a Maya user's hands stop if it differed (layer 1 or 2), or does only the picture differ
(layer 3)? Layers 1 and 2 follow Maya. For layer 3 the only check is that the Maya menu
opens the matching Blender feature.

With default settings the kit behaves like Maya. A behaviour that is not the Maya way comes in as an option, and
the option starts switched off.

## 2. The path of a command

```
entry  ->  tables  ->  owner  ->  Blender data
```

| Part | What it is | Where |
|---|---|---|
| Entry | A way into a command: menu item, hotkey, marking menu or hotbox item, shelf button, Channel Box row, Attribute Editor field, Status Line input, script command | `ui/`, `keymap/`, `marking/`, `command_line/` |
| Tables | What each entry runs. Menu path to operator: `ui/menu_map.py`. Menus and shelves: `ui/menu_data.py`, `ui/shelf_data.py` (generated, never edited by hand). Keys: `keymap/maya_patches_<area>.py`, listed in `keymap/maya_patches.py`; a Maya global hotkey outside the 3D View: `keymap/global_keys.py`. Marking menus and hotbox: `marking/menus.py` | `ui/`, `keymap/`, `marking/` |
| Owner | The one function or module that decides a Maya behaviour: which nodes, which one leads, which attribute, which unit, where in the world | mostly `operators/`; the Maya attribute model (channel read, write, key) is `ui/cb_*.py` |
| Blender data | What the owner writes: objects, bones, F-curves, mesh data | Blender |

- An entry only connects to the tables. It does not pick targets, convert values or place things itself.
- Every menu item, marking menu item, hotbox item and shelf button that runs a mapped menu command goes through
  its menu item (`allset.menu_item`, via `marking.modal.run_action`); a key runs the menu item's operator with the
  menu item's properties. `tests/test_entry_routes.py` fails otherwise; a deliberate difference goes in its allow
  list with a reason.
- What a finished command leaves behind (the undo step name, the echo line, what G repeats) is decided in
  `after_steps.py`, the same from every entry. Kit menu actions push their undo step through `undo_steps.command`.
- A script command calls the same owner. A new flag is added by widening the owner.
- An owner takes on no new call into the entry side (`command_line/`, `marking/`, `keymap/`); a change that adds
  one is looked at before it is merged.

Other fixed places: `compat.py` holds every Blender version difference (no `bpy.app.version` elsewhere);
lengths and placement go through `operators/units.maya_unit()` (Maya length 1 = one display unit); the Maya pivot
is the object origin plus `delta_location`.

## 3. One rule, one place

A Maya behaviour reached from more than one entry lives in one owner that every entry calls. A behaviour bug is
fixed in its owner; where there is none yet, make it and route the entries the bug goes through to it, rather
than patch one entry.

1. **Fix a fault where it is.** A wrong target (which nodes, which one leads) or a wrong attribute or unit
   conversion is fixed in its owner, never covered up in one entry.
2. **A new entry only connects to the tables.** Target, attribute values and world placement come from the owner;
   when the owner can't do the case, widen the owner. The attribute model stays in `ui/cb_*.py`.
3. **A fix or addition to a behaviour with several entries adds a `tests/test_*_one_rule.py` test.** It runs every
   entry the behaviour has in the hard scenes that apply, and checks that the result values, the targets and the
   undo step name are the same (section 6).
4. **Expected values in tests are written as numbers**, not computed with the kit's own conversion helpers.
5. **A commit that changes a shared module changes nothing else.** Shared modules: `ui/cb_*.py`,
   `command_line/cmds_shim.py`, `undo_steps.py`, `after_steps.py`, `operators/auto_key.py`,
   `operators/repeat_maya.py`, `marking/modal.py`. Its branch runs the tests found by searching for that module
   and the behaviour's name (GUI tests too), plus the tests that walk whole tables (`test_update_summary`,
   `test_entry_routes`, `test_owner_routes*`, `test_enable_disable`, the i18n tests). The integration branch moves
   only after the full headless suite passed on both Blenders on the merged tree.
6. **Two places with the same rule are merged only when a bug goes through them.** First show with a test that
   both give the same result; when they differ, don't merge until it is decided which one is right. When a
   behaviour is moved to its owner, all its entries move together.
7. **New tests run the behaviour through an entry** where they can. Guards that count routes to an owner and
   comparisons of two places are the exception.
8. **A commit that changes a behaviour to match Maya also updates the GUI tests** that look at that behaviour.
9. **A text-pattern guard is added only where its count can reach zero** (for example: a new definition of the
   lead node). Elsewhere keep a list of the places, each with the rule it follows; the list may only get shorter.

The register of owners is `tests/test_owner_routes*.py`: each row names an action, its owner and its entries, and
the test fails when an entry stops reaching the owner. A new owner gets a row there.

## 4. Adding a command

1. **Is it a new feature, and which layer?** A command, flag, node or attribute the kit does not have yet is a new
   feature. A difference in something the kit already has is a fix.
2. **Layers 1 and 2:** write down what the command has to do from each entry in each scene that applies.
   **Layer 3:** only that the menu opens the matching Blender feature.
3. **Owner:** widen the one that exists, or make it.
4. **Tables:** the menu path in `ui/menu_map.py`, the key in `keymap/maya_patches_<area>.py` (through `_add`, so
   the shadowing test sees it), the marking menu in `marking/menus.py`. An item that must win over another item on
   the same event goes first (`_add(..., first=True)`), returns PASS_THROUGH when it does not apply and is listed
   in `maya_patches.PASS_THROUGH_FIRST`. The menu and shelf tables are generated; the maintainer wires in new menu
   commands.
5. **Tests:** with more than one entry, a row in `tests/test_owner_routes*.py` and a `test_*_one_rule.py` test
   that takes its scenes from `tests/hard_scenes.py`.
6. **Translations:** a new or changed string (label, tooltip, notice) needs its text in `i18n/ja_JP.py`,
   `zh_HANS.py` and `zh_HANT.py`; then run `python tools/gen_i18n_template.py`.
7. **Changelog:** one line in `CHANGELOG.md` under Unreleased, saying what the kit does.

Maya hold keys are a press that starts a modal operator (`operators/hold.py`), not press / release pairs; new tap
or hold keys subclass `taphold.TapHoldBinding`.

## 5. Changing behaviour that is already released

The first question for every change: compared with the released version, does layer 1 or 2 behaviour change with
default settings?

- **No** (an owner made with unchanged results, layer 3, an error or crash fix, a change inside an option that is
  off by default): it goes in on its tests.
- **It brings back what an earlier version did:** that version is the reference.
- **Yes:** the change is written as lines, one per entry and scene. A line goes in when it makes the kit work like
  Maya, and the changelog entry says so together with what the kit did before; otherwise the released behaviour
  stays and the line waits on its branch. Lines that go by the kit's own rule are named in a list inside the test;
  the list may only get shorter.
- A known limit that stays is written down where its test is (an `OPEN` entry that says what the kit does, and a
  test that holds it as it is, so a change to it shows).

A fix that needs a new owner goes in as two steps:

1. Make the owner with unchanged results, together with a test showing the values in the hard scenes are the same
   before and after.
2. Change the behaviour in that one place.

If the places differ so that the first of the two is not possible, nothing is merged until it is decided which
one is right.

## 6. Tests

A test is a top-level `test_*` function that raises on failure; `raise kit.Skip("reason")` reports SKIP. Each
test file runs in its own `blender -b --factory-startup` with the extension installed in a sandbox under `tmp/`.
Helpers: `tests/kit.py`.

| Kind | Files | What it holds |
|---|---|---|
| Entry routes | `tests/test_entry_routes.py` | Menu, marking menu, hotbox, shelf and key of one command run the same menu item |
| Owner routes | `tests/test_owner_routes*.py` | Every entry of an action reaches its owner |
| One rule | `tests/test_*_one_rule.py` | Every entry of a behaviour gives the same values, targets and undo step name in the hard scenes |
| Hard scenes | `tests/hard_scenes.py` | The shared scenes for one-rule tests |
| Lifecycle | `tests/test_enable_disable.py` | Switching Maya mode off undoes everything it registered |
| GUI | `tests/gui/` | Simulated key and mouse events in a GUI Blender |

Hard scenes: a hidden object in the selection; the active object not in the selection; several objects selected;
a moved pivot; a parent; a constraint on the object; joints (Pose mode, skeleton edit, a connected child joint);
quaternion rotation; a locked channel, a nonkeyable and a hidden channel; a scene in another length unit; an
animation layer. A new or changed one-rule test takes them from `tests/hard_scenes.py`; a scene it leaves out is
named at the top of the test with the reason.

Picking tests for a change: not by issue number or file name alone. Search the tests (GUI too) for the changed
module, operator or default and run those; a change to something many places read (defaults, render, materials,
UV layout) runs every test that reads it. The gate is the full headless suite on both Blenders on the merged
tree.

```sh
python tools/build.py                    # dist/maya-workflow-kit-<version>.zip
python tests/run.py                      # build, install into tmp/test_env, run every tests/test_*.py
python tests/run.py -k a,b --no-build    # only test files whose name contains a or b, reuse the zip
python tests/run.py --blenders 5.2,5.3   # the same files on both Blenders, one after the other
python tests/gui/run.py -k a,b           # GUI tests (on Windows on a hidden desktop)
python tests/integration/run.py          # joint / Channel Box / weight-paint GUI checks
python tools/gen_i18n_template.py        # rewrite i18n/template_en.json (--check exits 1 when stale)
python tools/release_check.py            # build, validate, clean install + enable, first-start checks on both Blenders
```

Set `BLENDER` to a Blender executable, or pass `--blender` (a path or a version). Runs share a limit on Blender
processes (`tools/blender_slots.py`). Run the GUI suite with `-k`; the full GUI suite belongs to release
preparation. A release also needs every `tests/test_*_one_rule.py` to have passed on both Blenders
(`tools/release_check.py` checks it).

Every run uses `--factory-startup` and a user config under `tmp/`; your own Blender settings are never read or
written.

## 7. Store rules

- The kit ships no theme and never writes `bpy.context.preferences.*` or `keyconfigs.active`. Maya keys are add-on
  keyconfig items.
- It writes nothing outside extension folders.
- Maya mode (`maya_mode`) is off after install.
- `src/allset/__init__.py` registers two groups: CORE always, MODE only while Maya mode is on. Switching back to
  Blender unregisters MODE, so every sub-package's `unregister()` undoes everything it registered: classes,
  properties, keymap items, handlers, appended draw functions.
- Generated files are never edited by hand: change the generator and rerun it (`startup.blend` comes from
  `tools/make_startup.py`).
- Maya scripts, icons and resource files are never copied; the kit re-implements behaviour in its own code.

"""Round trip between two kit versions: a scene and settings made with OLD, opened and saved with NEW, opened with
OLD again.

    python tools/qa/qa_roundtrip.py --old OLD.zip [--new NEW.zip] [--blender 5.2|5.3|EXE] [--sandbox NAME]

NEW defaults to dist/maya-workflow-kit-<manifest version>.zip (``python tools/build.py`` first). Sandbox
tmp/<NAME>/{config,scripts,extensions,datafiles,out} (default qa_roundtrip_<minor>), made before any Blender starts;
every Blender asserts that bpy.utils.user_resource('CONFIG') is inside it. Every Blender goes through
tools/blender_slots.py; the GUI ones run on the invisible desktop (tools/hidden_desktop.py).

 1 install OLD (``extension install-file --enable``, clean config)
 2 OLD, background: Maya mode on, three preferences, saved option values (Orient Joint, Grid Options), a user shelf
   button, a hotkey change, Export Settings (settings_old.json); the scene A.blend: constraints made by script
   commands (two targets with Maintain Offset, one target with a weight), a lattice with a moved lattice point, a
   wave, a shrinkWrap, a cluster, a 4-joint chain with an RP IK handle, a 3-joint chain with Rotate keys and a
   Translate key on its connected middle joint
 3 OLD, GUI: open A.blend, wait for the kit's timers, record (frames 1 / 10 / 20: object matrices, deformed points,
   joint positions, curves, constraints, modifiers; preferences, option values, shelves, hotkeys)
 4 install NEW over it
 5 NEW, GUI: open A.blend, wait, record, Save As B.blend; read the Orient Joint option values kept by OLD; Import
   Settings settings_old.json, Export settings_new.json
 6 NEW, background: open B.blend, add the same things made the way NEW makes them, NEW's Orient Joint option values,
   save B2.blend
 7 NEW, GUI: open B2.blend, wait, record, Save As B3.blend; then move each IK handle and record whether the end
   joint follows
 8 install OLD over it again
 9 OLD, GUI: open B3.blend, wait, record, the IK handles moved the same way; Import Settings settings_new.json
Every Blender's log is searched for Python tracebacks. Results: tmp/<NAME>/out/roundtrip.json (differences
upgrade = 3 vs 5, back = 7 vs 9, per object and value) and a short summary on stdout. Differences are listed, not
judged: some come from changes made on purpose.
The script runs itself inside Blender as the probe (``-- <mode> OUT.json``).
"""

import json
import os
import sys

try:
    import bpy  # noqa: F401
    IN_BLENDER = True
except ImportError:
    IN_BLENDER = False

FRAMES = (1, 10, 20)
TOL = 1e-3


# =============================================================================================================
# probe (inside Blender)
# =============================================================================================================

if IN_BLENDER:
    import io
    import math
    import traceback
    from importlib import import_module

    import addon_utils
    import bpy
    from mathutils import Vector

    KIT = "bl_ext.user_default.allset"
    SANDBOX = os.environ["QA_RT_SANDBOX"]
    OUT = os.environ["QA_RT_OUT"]

    class _Tee(io.TextIOBase):
        def __init__(self, real):
            self.real, self.buf = real, []

        def write(self, s):
            self.buf.append(s)
            return self.real.write(s)

        def flush(self):
            self.real.flush()

    TEE = _Tee(sys.stderr)
    sys.stderr = TEE

    def kit(name):
        return import_module(KIT + "." + name)

    def _assert_sandbox():
        config = os.path.normcase(os.path.abspath(bpy.utils.user_resource('CONFIG')))
        assert config.startswith(os.path.normcase(os.path.abspath(SANDBOX))), config

    def _r(v, n=4):
        return [round(float(x), n) for x in v]

    def _populate():
        """-b leaves the default keyconfig empty: fill it from Blender's keymap data so keyconfigs.user exists."""
        kcs = bpy.context.window_manager.keyconfigs
        km = kcs.default.keymaps.get("Object Mode")
        if km is None or len(km.keymap_items) == 0:
            from bl_keymap_utils.io import keyconfig_init_from_data
            path = bpy.utils.system_resource('SCRIPTS', path="presets/keyconfig/keymap_data")
            if path not in sys.path:
                sys.path.insert(0, path)
            import blender_default
            keyconfig_init_from_data(kcs.default, blender_default.generate_keymaps(blender_default.Params()))
        kcs.update()

    # --- record --------------------------------------------------------------------------------------------------

    def _kit_version():
        for mod in addon_utils.modules():
            if mod.__name__ == KIT:
                return ".".join(map(str, addon_utils.module_bl_info(mod).get("version", ())))
        return ""

    def _settings():
        out = {"kit_version": _kit_version(), "maya_mode": None}
        if KIT not in bpy.context.preferences.addons:
            return out
        p = bpy.context.preferences.addons[KIT].preferences
        out["maya_mode"] = bool(getattr(p, "maya_mode", False))
        sio = kit("settings_io")
        out["prefs_set"] = sio.export_preferences(p)
        try:
            out["option_settings"] = json.loads(p.option_settings or "{}")
        except ValueError:
            out["option_settings"] = {"<unreadable>": p.option_settings}
        try:
            out["hotkeys"] = sio.export_hotkeys(bpy.context) if kit("switch").is_on() else None
        except Exception:
            out["hotkeys"] = "error: " + traceback.format_exc()[-300:]
        out["user_shelves"] = sio._read(sio._shelf_path())
        return out

    def _cons(owner):
        return [[c.name, c.type, getattr(getattr(c, "target", None), "name", None), round(c.influence, 4),
                 bool(c.mute)] for c in getattr(owner, "constraints", ())]

    def _ob_record(ob, dg):
        ev = ob.evaluated_get(dg)
        rec = {"type": ob.type, "parent": ob.parent.name if ob.parent else None,
               "loc": _r(ev.matrix_world.translation), "rot": _r(ev.matrix_world.to_quaternion()),
               "scale": _r(ev.matrix_world.to_scale()),
               "modifiers": [[m.name, m.type, bool(m.show_viewport)] for m in getattr(ob, "modifiers", ())],
               "constraints": _cons(ob), "kit_props": sorted(k for k in ob.keys() if k.startswith("allset"))}
        if ob.type == 'MESH':
            me = ev.to_mesh()
            mw = ev.matrix_world
            rec["points"] = [_r(mw @ v.co) for v in me.vertices]
            ev.to_mesh_clear()
        elif ob.type == 'LATTICE':
            lat = ob.data
            rec["lattice"] = {"interp": [lat.interpolation_type_u, lat.interpolation_type_v,
                                         lat.interpolation_type_w],
                              "points": [_r(p.co_deform) for p in lat.points]}
        elif ob.type == 'ARMATURE' and ob.pose is not None:
            mw = ev.matrix_world
            rec["bones"] = {pb.name: {"head": _r(mw @ pb.head), "tail": _r(mw @ pb.tail),
                                      "connect": bool(pb.bone.use_connect), "constraints": _cons(pb)}
                            for pb in ev.pose.bones}
        return rec

    def _fcurves(act):
        fcs = []
        for layer in getattr(act, "layers", ()):
            for strip in layer.strips:
                for bag in getattr(strip, "channelbags", ()):
                    fcs += list(bag.fcurves)
        if not fcs and hasattr(act, "fcurves"):
            try:
                fcs = list(act.fcurves)
            except Exception:
                pass
        return fcs

    def _curves(ob):
        ad = ob.animation_data
        act = ad.action if ad is not None else None
        if act is None:
            return None
        out = [[fc.data_path, fc.array_index, [_r(k.co) + [k.interpolation] for k in fc.keyframe_points],
                [m.type for m in fc.modifiers], bool(fc.mute)] for fc in _fcurves(act)]
        return sorted(out, key=lambda x: (x[0], x[1]))

    def record():
        sc = bpy.context.scene
        keep = sc.frame_current
        out = {"settings": _settings(), "frames": {}, "curves": {},
               "objects": sorted(o.name for o in bpy.data.objects)}
        for ob in bpy.data.objects:
            c = _curves(ob)
            if c:
                out["curves"][ob.name] = c
        for f in FRAMES:
            sc.frame_set(f)
            bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            out["frames"][str(f)] = {ob.name: _ob_record(ob, dg) for ob in bpy.data.objects}
        sc.frame_set(keep)
        return out

    def ik_follow():
        """Each IK handle moved by (-0.3, 0.2, -0.8) display units (within the chain's reach) at frame 1: how far its end joint is from it before
        and after (a chain that follows stays about as near as before)."""
        res = {}
        sc = bpy.context.scene
        sc.frame_set(1)
        k = kit("operators.units").maya_unit(sc)
        for h in [o for o in bpy.data.objects if o.type == 'EMPTY' and o.name.startswith("ikHandle")]:
            arm, end = None, None
            for ob in bpy.data.objects:
                if ob.type == 'ARMATURE' and ob.pose is not None:
                    for pb in ob.pose.bones:
                        for c in pb.constraints:
                            if c.type == 'IK' and getattr(c, "target", None) == h:
                                arm, end = ob, pb.name
            if arm is None:
                continue

            def gap():
                bpy.context.view_layer.update()
                dg = bpy.context.evaluated_depsgraph_get()
                ea = arm.evaluated_get(dg)
                tip = ea.matrix_world @ ea.pose.bones[end].tail
                return round((tip - h.evaluated_get(dg).matrix_world.translation).length / k, 4)

            before = gap()
            h.location = h.location + Vector((-0.3, 0.2, -0.8)) * k
            after = None
            for _ in range(3):
                after = gap()
            res[h.name] = {"before": before, "after": after}
        return res

    # --- build ---------------------------------------------------------------------------------------------------

    def _deselect():
        for o in bpy.context.view_layer.objects:
            o.select_set(False)

    def _select(*obs):
        _deselect()
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[-1]

    def _object_mode():
        if bpy.context.object is not None and bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

    def _script(log, label, src):
        ok, msg = kit("ui.shelf_run").run_script(bpy.context, label, src)
        log.setdefault("scripts", {})[label] = [bool(ok), str(msg)[:400]]
        _object_mode()

    def _chain(points, log, label):
        _object_mode()
        _deselect()
        log.setdefault("built", {})[label] = list(bpy.ops.allset.joint_tool(points=json.dumps(points)))
        arm = bpy.context.active_object
        _object_mode()
        return arm

    def _ik(arm, log, label):
        cb = kit("ui.channel_box")
        _select(arm)
        bpy.ops.object.mode_set(mode='POSE')
        names = [b.name for b in arm.data.bones]
        for pb in arm.pose.bones:
            cb.set_bone_selected(pb, pb.name in (names[0], names[-1]))
        arm.data.bones.active = arm.data.bones[names[-1]]
        res = bpy.ops.allset.ik_handle()
        log.setdefault("built", {})[label] = [list(res), bpy.context.active_object.name]
        _object_mode()

    def _step(log, label, fn):
        try:
            log.setdefault("built", {})[label] = fn()
        except Exception:
            log.setdefault("built", {})[label] = "error: " + traceback.format_exc()[-600:]
        _object_mode()

    def build_common(log, tag, dx=0.0):
        """What both versions make from the same entries (script commands, Deform menu, Joint Tool, IK Handle)."""
        sc = bpy.context.scene
        k = kit("operators.units").maya_unit(sc)
        create = kit("operators.create")
        deformers = kit("operators.deformers")
        _script(log, tag + "_constraints", "\n".join([
            "import maya.cmds as cmds",
            f"a = cmds.spaceLocator(n='{tag}LocA')[0]", f"b = cmds.spaceLocator(n='{tag}LocB')[0]",
            f"cmds.move({3 + dx}, 1, 0, a)", f"cmds.move({-2 + dx}, 4, 1, b)",
            f"c = cmds.polyCube(n='{tag}CnsCube')[0]", f"cmds.move({dx}, 0, 5, c)",
            "cmds.parentConstraint(a, b, c, mo=True)",
            f"d = cmds.polyCube(n='{tag}PtCube')[0]",
            "cmds.pointConstraint(a, d, w=0.5)",
            f"cmds.setKeyframe(a, at='translateX', t=1, v={3 + dx})",
            f"cmds.setKeyframe(a, at='translateX', t=20, v={-3 + dx})",
        ]))

        def lattice():
            cube = create.create(bpy.context, 'CUBE')
            _object_mode()
            cube.name = tag + "FfdCube"
            cube.location = ((6 + dx) * k, 0, 0)
            _select(cube)
            before = set(bpy.data.objects)
            res = list(bpy.ops.allset.deformer(kind='LATTICE'))
            lob = next((o for o in set(bpy.data.objects) - before if o.type == 'LATTICE'), None)
            if lob is not None:
                p = lob.data.points[len(lob.data.points) // 2]
                p.co_deform = Vector(p.co) + Vector((0.4, 0.0, 0.2))
            return [res, lob.name if lob else None]
        _step(log, tag + "_lattice", lattice)

        def wave():
            plane = create.create(bpy.context, 'PLANE', overrides={"subdivisionsWidth": 10,
                                                                    "subdivisionsHeight": 10})
            _object_mode()
            plane.name = tag + "WavePlane"
            plane.location = ((-6 + dx) * k, 0, 0)
            _select(plane)
            deformers.create(bpy.context, 'WAVE', {"max_radius": 5.0, "amplitude": 0.3, "wavelength": 1.0})
            return "ok"
        _step(log, tag + "_wave", wave)

        def shrink():
            body = create.create(bpy.context, 'CUBE')
            _object_mode()
            body.name = tag + "WrapCube"
            body.location = (dx * k, 6 * k, 0)
            target = create.create(bpy.context, 'SPHERE')
            _object_mode()
            target.name = tag + "WrapSphere"
            target.location = (dx * k, 6 * k, 0)
            target.scale = (1.6, 1.6, 1.6)
            _select(body, target)
            return list(bpy.ops.allset.deformer(kind='SHRINK_WRAP'))
        _step(log, tag + "_shrinkwrap", shrink)

        def cluster():
            cl = create.create(bpy.context, 'CUBE')
            _object_mode()
            cl.name = tag + "ClusterCube"
            cl.location = (dx * k, -6 * k, 0)
            _select(cl)
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='DESELECT')
            _object_mode()
            for v in cl.data.vertices:
                v.select = v.co.z > 0
            bpy.ops.object.mode_set(mode='EDIT')
            res = list(bpy.ops.allset.cluster())
            _object_mode()
            h = bpy.context.active_object
            if h is not None and h is not cl:
                h.location = h.location + Vector((0.5, 0, 0.5)) * k
            return [res, h.name if h else None]
        _step(log, tag + "_cluster", cluster)

        arm = _chain([[x * k for x in p] for p in ((10 + dx, 0, 0), (10.8 + dx, 0, 2), (10.4 + dx, 0, 4),
                                                   (11 + dx, 0, 6))], log, tag + "_ik_chain")
        if arm is not None and arm.type == 'ARMATURE':
            arm.name = tag + "IkSkel"
            _step(log, tag + "_ik_handle", lambda: _ik(arm, log, tag + "_ik_handle_op"))
        arm = _chain([[x * k for x in p] for p in ((-10 + dx, 0, 0), (-10 + dx, 0, 2), (-10 + dx, 0, 4))], log,
                     tag + "_key_chain")
        if arm is not None and arm.type == 'ARMATURE':
            arm.name = tag + "KeySkel"

            def keys():
                _select(arm)
                bpy.ops.object.mode_set(mode='POSE')
                names = [b.name for b in arm.data.bones]
                pb = arm.pose.bones[names[0]]
                pb.rotation_mode = 'XYZ'
                for f, deg in ((1, 0.0), (10, 35.0), (20, -15.0)):
                    pb.rotation_euler = (0.0, 0.0, math.radians(deg))
                    pb.keyframe_insert("rotation_euler", frame=f)
                mid = arm.pose.bones[names[1]]
                for f, x in ((1, 0.0), (20, 0.5)):
                    mid.location = (x, 0.0, 0.0)
                    mid.keyframe_insert("location", frame=f)
                return {"mid_connected": bool(mid.bone.use_connect)}
            _step(log, tag + "_keys", keys)
        sc.frame_set(1)

    def settings_old(log):
        if KIT not in bpy.context.preferences.addons:
            addon_utils.enable(KIT, default_set=True)
            log["enabled_by_probe"] = True
        kit("welcome").opt_in(open_layout=False)
        _populate()
        p = bpy.context.preferences.addons[KIT].preferences
        p.select_through = not p.select_through
        items = [i.identifier for i in p.bl_rna.properties["cb_speed"].enum_items]
        p.cb_speed = next(i for i in items if i != p.cb_speed)
        p.curve_color_rules = "roundtrip marker"
        ow = kit("operators.option_windows")
        ow.store("op_orient_joint", {"world": "X+", "children": False})
        ow.store("grid_options", {**(ow.saved("grid_options") or {}), "size": 24.0, "spacing": 6.0})
        log["shelf_added"] = repr(kit("ui.shelf_store").add_menu_item(bpy.context, "Mesh/Combine"))
        he = kit("ui.hotkey_editor")
        row = next(r for r in he.rows() if r["command"] == "SelectToggleMode" and r["context"] == "global")
        log["hotkey_assign"] = list(bpy.ops.allset.hotkey_assign(row=row["index"], key="F6", ctrl=True))
        _data, notes = kit("settings_io").export_file(bpy.context, os.path.join(OUT, "settings_old.json"))
        log["export_notes"] = notes
        bpy.ops.wm.save_userpref()

    def mode_make_old(log):
        settings_old(log)
        sc = bpy.context.scene
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        sc.unit_settings.system, sc.unit_settings.length_unit, sc.unit_settings.scale_length = \
            'METRIC', 'CENTIMETERS', 0.01
        sc.frame_start, sc.frame_end = 1, 20
        build_common(log, "old")
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "A.blend"))

    def mode_add_new(log):
        bpy.ops.wm.open_mainfile(filepath=os.path.join(OUT, "B.blend"))
        _populate()
        build_common(log, "new", dx=40.0)
        kit("operators.option_windows").store("op_allset_orient_joint", {"world": "Z-", "children": True})
        bpy.ops.wm.save_userpref()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "B2.blend"))

    # --- GUI phases: wait for the kit's timers, then record ------------------------------------------------------

    def _import(log, name, label):
        try:
            log[label] = kit("settings_io").import_file(bpy.context, os.path.join(OUT, name))
        except Exception:
            log[label] = "error: " + traceback.format_exc()[-800:]
        log["settings_after_import"] = _settings()

    def gui_after(log, mode):
        if mode == "gui_new_save":
            bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "B.blend"))
            ow = kit("operators.option_windows")
            log["older_option_read"] = [ow.saved("op_allset_orient_joint"), ow.saved("op_orient_joint")]
            _import(log, "settings_old.json", "import_old_settings")
            kit("settings_io").export_file(bpy.context, os.path.join(OUT, "settings_new.json"))
            bpy.ops.wm.save_userpref()
        if mode == "gui_follow":
            bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "B3.blend"))
        if mode in ("gui_follow", "gui_old_back"):
            log["ik_follow"] = ik_follow()
        if mode == "gui_old_back":
            _import(log, "settings_new.json", "import_new_settings")

    def finish(log, out):
        text = "".join(TEE.buf)
        log["tracebacks"] = text.count("Traceback (most recent call last)")
        i = text.find("Traceback")
        log["traceback_text"] = text[i:i + 3000] if i >= 0 else ""
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(log, fh, indent=1, default=str)

    def probe_main():
        _assert_sandbox()
        mode, out = sys.argv[sys.argv.index("--") + 1:][:2]
        log = {"mode": mode, "file": bpy.data.filepath}
        if mode.startswith("gui"):
            state = {"ticks": 0}

            def tick():
                state["ticks"] += 1
                if state["ticks"] < 6:            # the kit's load timers run meanwhile
                    return 0.5
                try:
                    log["record"] = record()
                    gui_after(log, mode)
                except Exception:
                    log["error"] = traceback.format_exc()[-2500:]
                finish(log, out)
                bpy.ops.wm.quit_blender()
                return None

            bpy.app.timers.register(tick, first_interval=1.0)
            return
        try:
            _populate()
            if mode == "make_old":
                mode_make_old(log)
            elif mode == "add_new":
                mode_add_new(log)
        except Exception:
            log["error"] = traceback.format_exc()[-2500:]
        finish(log, out)

    probe_main()


# =============================================================================================================
# driver (plain Python)
# =============================================================================================================

else:
    import argparse
    import hashlib
    import shutil
    import subprocess
    from pathlib import Path

    HERE = Path(__file__).resolve().parent
    ROOT = HERE.parents[1]
    sys.path.insert(0, str(ROOT / "tools"))          # driver process only
    import blender_slots  # noqa: E402
    import build  # noqa: E402
    import hidden_desktop  # noqa: E402

    def sandbox_env(sandbox):
        assert sandbox.resolve().is_relative_to((ROOT / "tmp").resolve()), sandbox
        if sandbox.exists():
            shutil.rmtree(sandbox)
        env = os.environ.copy()
        for var, sub in (("BLENDER_USER_CONFIG", "config"), ("BLENDER_USER_SCRIPTS", "scripts"),
                         ("BLENDER_USER_EXTENSIONS", "extensions"), ("BLENDER_USER_DATAFILES", "datafiles")):
            d = sandbox / sub
            d.mkdir(parents=True)           # must exist, else Blender silently uses the real folder
            env[var] = str(d)
        (sandbox / "out").mkdir()
        env["ALLSET_PROJECTS_DIR"] = str(sandbox / "projects")
        env["ALLSET_NO_WELCOME"] = "1"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONUNBUFFERED"] = "1"
        env["QA_RT_SANDBOX"] = str(sandbox)
        env["QA_RT_OUT"] = str(sandbox / "out")
        env.pop("ALLSET_NO_SLOTS", None)
        return env

    def sha256(path):
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()

    # --- compare -------------------------------------------------------------------------------------------------

    def _num_diff(a, b):
        """Largest difference of two nested number lists, or None when they differ otherwise."""
        if isinstance(a, bool) or isinstance(b, bool):
            return 0.0 if a == b else None
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return abs(a - b)
        if isinstance(a, list) and isinstance(b, list):
            if len(a) != len(b):
                return None
            worst = 0.0
            for x, y in zip(a, b):
                d = _num_diff(x, y)
                if d is None:
                    return None
                worst = max(worst, d)
            return worst
        return 0.0 if a == b else None

    def compare(before, after, label):
        """Differences between two records: [[where, what, before, after]]."""
        out = []
        if before is None or after is None:
            return [[label, "record missing", before is None, after is None]]
        gone = sorted(set(before["objects"]) - set(after["objects"]))
        new = sorted(set(after["objects"]) - set(before["objects"]))
        if gone:
            out.append(["objects", "gone", gone, None])
        if new:
            out.append(["objects", "added", None, new])
        for f, obs in before["frames"].items():
            for name, rec in obs.items():
                rec2 = after["frames"].get(f, {}).get(name)
                if rec2 is None:
                    continue
                for key in sorted(set(rec) | set(rec2)):
                    a, b = rec.get(key), rec2.get(key)
                    if key == "bones" and a and b:
                        for bn in sorted(set(a) | set(b)):
                            for bk in ("head", "tail", "connect", "constraints"):
                                x, y = (a.get(bn) or {}).get(bk), (b.get(bn) or {}).get(bk)
                                d = _num_diff(x, y)
                                if d is None or d > TOL:
                                    out.append([f"frame {f} {name}.{bn}", bk, x,
                                                y if d is None else f"{y} (max diff {d:.4g})"])
                        continue
                    d = _num_diff(a, b)
                    if d is None or d > TOL:
                        if key == "points":
                            out.append([f"frame {f} {name}", key, f"{len(a or [])} points",
                                        f"{len(b or [])} points" if d is None else f"max point diff {d:.4g}"])
                        elif key == "lattice":
                            out.append([f"frame {f} {name}", key, a and a.get("interp"), b and b.get("interp")])
                        else:
                            out.append([f"frame {f} {name}", key, a, b])
        for name in sorted(set(before["curves"]) | set(after["curves"])):
            a, b = before["curves"].get(name), after["curves"].get(name)
            d = _num_diff(a, b)
            if d is None or d > TOL:
                out.append([f"curves {name}", "curves", a, b])
        sa, sb = before.get("settings", {}), after.get("settings", {})
        for key in ("maya_mode", "prefs_set", "option_settings", "hotkeys", "user_shelves"):
            x, y = sa.get(key), sb.get(key)
            if x != y:
                if isinstance(x, dict) and isinstance(y, dict):
                    x, y = ({k: v for k, v in x.items() if y.get(k) != v},
                            {k: v for k, v in y.items() if x.get(k) != v})
                out.append(["settings", key, x, y])
        return out

    # --- run -----------------------------------------------------------------------------------------------------

    def main(argv=None):
        ap = argparse.ArgumentParser()
        ap.add_argument("--blender", default=os.environ.get("BLENDER", "5.2"))
        ap.add_argument("--old", required=True)
        ap.add_argument("--new", default=str(build.ext_zip()))
        ap.add_argument("--sandbox", default="")
        args = ap.parse_args(argv)
        bl = build.blender_exe(args.blender)
        folder = Path(bl).parent.name
        minor = ".".join(folder.split("-")[1].split(".")[:2]) if folder.startswith("blender-") else "x"
        sandbox = ROOT / "tmp" / (args.sandbox or f"qa_roundtrip_{minor}")
        env = sandbox_env(sandbox)
        out = sandbox / "out"
        me = str(Path(__file__).resolve())
        res = {"blender": bl, "old_zip": args.old, "old_sha256": sha256(args.old), "new_zip": args.new,
               "new_sha256": sha256(args.new), "phases": {}}

        def run(label, cmd, timeout=600):
            with blender_slots.slot(f"qa roundtrip {label}"):
                try:
                    r = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                       encoding="utf-8", errors="replace", timeout=timeout)
                    rc, log = r.returncode, r.stdout + r.stderr
                except subprocess.TimeoutExpired as ex:
                    rc, log = "timeout", str(ex.stdout or "") + str(ex.stderr or "")
            (out / f"{label}.log").write_text(log, encoding="utf-8")
            phase = {"rc": rc, "log_tracebacks": log.count("Traceback (most recent call last)")}
            i = log.find("Traceback (most recent call last)")
            if i >= 0:
                phase["first_traceback"] = log[i:i + 1500]
            res["phases"][label] = phase
            print(f"QA-RT {label}: rc {rc}, tracebacks in log {phase['log_tracebacks']}", flush=True)
            return rc

        def probe(label, mode, blend=None, gui=False):
            path = out / f"{label}.json"
            cmd = [bl] + ([] if gui else ["-b"]) + ([str(blend)] if blend else []) + \
                ["--python", me, "--", mode, str(path)]
            run(label, cmd)
            data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
            if data is not None:
                res["phases"][label].update({k: data.get(k) for k in (
                    "error", "tracebacks", "traceback_text", "built", "scripts", "ik_follow", "older_option_read",
                    "import_old_settings",
                    "import_new_settings") if data.get(k)})
            return data

        install = [bl, "--command", "extension", "install-file", "-r", "user_default", "--enable"]
        run("1_install_old", [bl, "--factory-startup"] + install[1:] + [args.old])
        probe("2_make_old", "make_old")
        a_old = probe("3_old_opens_A", "gui_measure", out / "A.blend", gui=True)
        run("4_install_new", install + [args.new])
        a_new = probe("5_new_opens_A", "gui_new_save", out / "A.blend", gui=True)
        probe("6_new_adds", "add_new")
        b_new = probe("7_new_opens_B2", "gui_follow", out / "B2.blend", gui=True)
        run("8_install_old_again", install + [args.old])
        b_old = probe("9_old_opens_B3", "gui_old_back", out / "B3.blend", gui=True)
        res["upgrade_differences"] = compare((a_old or {}).get("record"), (a_new or {}).get("record"), "upgrade")
        res["back_differences"] = compare((b_new or {}).get("record"), (b_old or {}).get("record"), "back")
        res["settings"] = {"old_made": ((a_old or {}).get("record") or {}).get("settings"),
                           "new_after_import": (a_new or {}).get("settings_after_import"),
                           "old_back": ((b_old or {}).get("record") or {}).get("settings"),
                           "old_after_import_new": (b_old or {}).get("settings_after_import")}
        res["ik_follow"] = {"new": (b_new or {}).get("ik_follow"), "old_back": (b_old or {}).get("ik_follow")}
        (out / "roundtrip.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        print("QA-RT tracebacks per phase:", {k: v.get("log_tracebacks") for k, v in res["phases"].items()})
        print("QA-RT differences: upgrade", len(res["upgrade_differences"]), "back", len(res["back_differences"]))
        print("QA-RT ik_follow:", json.dumps(res["ik_follow"]))
        print("QA-RT result:", out / "roundtrip.json")
        return 0

    if __name__ == "__main__":
        hidden_desktop.ensure_hidden()
        sys.exit(main())

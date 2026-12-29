"""Issue #1045: moving a hidden group after rotating it failed with
'keyword "orient_axis" unrecognized'. The gizmo can leave properties from the previous transform on
allset.group_transform, and transform.translate / transform.trackball don't accept orient_axis."""
from contextlib import contextmanager
from importlib import import_module

import bpy

import kit

group = import_module(kit.MODULE + '.operators.group')


@contextmanager
def hidden_group():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    root = bpy.data.objects.new("group1", None)
    bpy.context.scene.collection.objects.link(root)
    for ob in bpy.context.scene.objects:
        ob.select_set(False)
    root.select_set(True)
    bpy.context.view_layer.objects.active = root
    bpy.context.view_layer.update()
    area = next(a for a in bpy.context.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    space = area.spaces.active
    old = space.show_object_viewport_empty
    try:
        with bpy.context.temp_override(area=area, region=region):
            space.show_object_viewport_empty = False
            yield bpy.context, root
    finally:
        space.show_object_viewport_empty = old


def call(context, **kwargs):
    """Run ALLSET_OT_group_transform.invoke with the properties a gizmo would set, and record what it
    passes on to the bpy.ops.transform operator."""
    values = dict(kwargs)
    holder = type("Op", (), {})()
    holder.properties = type("Keys", (), {"keys": lambda self: list(values)})()
    for name, value in values.items():
        setattr(holder, name, value)
    calls = []
    real = bpy.ops.transform

    class Recorder:
        def __getattr__(self, name):
            op = getattr(real, name)

            def wrapper(*args, **kw):
                calls.append((name, kw))
                return op(*args, **kw)
            wrapper.get_rna_type = op.get_rna_type
            return wrapper

    bpy.ops.transform = Recorder()
    try:
        result = group.ALLSET_OT_group_transform.invoke(holder, context, None)
    finally:
        bpy.ops.transform = real
    return result, calls


def test_move_after_rotate_ignores_leftover_orient_axis():
    with hidden_group() as (ctx, root):
        # orient_axis left over from a previous rotation, as in the report
        result, calls = call(ctx, operation='translate', orient_axis='Z', release_confirm=True)
        assert result in ({'FINISHED'}, {'CANCELLED'}), result
        assert [name for name, _ in calls] == ['translate'], calls
        assert 'orient_axis' not in calls[0][1], calls
        assert calls[0][1].get('release_confirm') is True, calls


def test_trackball_ignores_properties_it_does_not_support():
    with hidden_group() as (ctx, root):
        result, calls = call(ctx, operation='trackball', orient_axis='Z', orient_type='VIEW',
                             constraint_axis=(False, False, True), release_confirm=True)
        assert result in ({'FINISHED'}, {'CANCELLED'}), result
        assert [name for name, _ in calls] == ['trackball'], calls
        passed = calls[0][1]
        assert not {'orient_axis', 'orient_type', 'constraint_axis'} & set(passed), calls
        assert passed.get('release_confirm') is True, calls


def test_rotate_still_receives_orient_axis():
    with hidden_group() as (ctx, root):
        result, calls = call(ctx, operation='rotate', orient_axis='X', constraint_axis=(True, False, False),
                             release_confirm=True)
        assert result in ({'FINISHED'}, {'CANCELLED'}), result
        assert [name for name, _ in calls] == ['rotate'], calls
        passed = calls[0][1]
        assert passed.get('orient_axis') == 'X', calls
        assert tuple(passed.get('constraint_axis')) == (True, False, False), calls

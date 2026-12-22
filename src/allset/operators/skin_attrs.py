# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya skinCluster attributes on the Channel Box INPUTS: Envelope, Skinning Method, Use Components, Normalize Weights,
Deform User Normals (Maya's keyable skinCluster attributes, in that order). Skinning Method and Normalize Weights are
written through their owners (``skin_method.set_method``, ``skin_normalize_weights.apply_mode``), the same as the
Attribute Editor and the Skin menu. Blender's Armature modifier has no envelope, no component weighting and always
carries custom normals with the deformation: those rows show 1 / off / on and keep their value.
"""

import bpy

from . import skin_method
from .deformers import Attr


class ChoiceAttr(Attr):
    """An enum attribute: the value is an index into ``choices`` (Channel Box entry kind ENUM)."""

    def __init__(self, key, label, choices, get, set_):
        super().__init__(key, label, "ENUM", get, set_)
        self.choices = tuple(choices)


def _fixed(value):
    def get(_md):
        return value

    def set_(_md, _v):
        pass                # nothing in the kit's skin holds it: the row keeps its value
    return get, set_


def _method_get(md):
    return skin_method.METHODS.index(skin_method.method_of(md.id_data) or "CLASSIC_LINEAR")


def _method_set(md, v):
    skin_method.set_method(md.id_data, skin_method.METHODS[int(v)])


_NORMALIZE = ("NONE", "INTERACTIVE", "POST")


def _normalize_get(md):
    from . import skin_cluster
    return _NORMALIZE.index(skin_cluster.normalize_mode(md.id_data))


def _normalize_set(md, v):
    from . import skin_normalize_weights
    skin_normalize_weights.apply_mode(bpy.context, [md.id_data], _NORMALIZE[int(v)])


ATTRS = [Attr("envelope", "Envelope", "NONE", *_fixed(1.0)),
         ChoiceAttr("skinningMethod", "Skinning Method", ("Classic Linear", "Dual Quaternion", "Weight Blended"),
                    _method_get, _method_set),
         Attr("useComponents", "Use Components", "BOOL", *_fixed(False)),
         ChoiceAttr("normalizeWeights", "Normalize Weights", ("None", "Interactive", "Post"),
                    _normalize_get, _normalize_set),
         Attr("deformUserNormals", "Deform User Normals", "BOOL", *_fixed(True))]


def is_skin(md):
    """``md`` is a skin's Armature modifier (Maya: a skinCluster), not the Weight Blended half of one."""
    return (md.type == 'ARMATURE' and md.object is not None and md.object.type == 'ARMATURE'
            and not skin_method.is_part(md))


def attrs(md):
    """The skinCluster attributes of modifier ``md``, or None (not a skin)."""
    return ATTRS if isinstance(md, bpy.types.Modifier) and is_skin(md) else None

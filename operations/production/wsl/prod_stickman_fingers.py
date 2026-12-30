"""The fingers of prod ai stickman (a part of prod_stickman_blend.py, which runs inside Blender). A hand is a
ball; four fingers and a thumb grow out of it when it is raised and has a shape (prod_stickman_library.py).
They spread so that the camera sees them, as hands are drawn."""

import math

import bmesh
import bpy
from mathutils import Vector as V
from prod_stickman_stage import UP, put

R, LONG = 0.0235, 0.108  # of a finger, metres
HAND = 0.05  # from the middle of the hand to where a finger begins
NONE = 1e-4


def capsule(m, r):
    """A finger that begins at 0 and is LONG long, up."""
    me = bpy.data.meshes.new("finger")
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=r)
    for v in bm.verts:
        if v.co.z > 0:
            v.co.z += LONG - r
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me)
    bm.free()
    me.materials.append(m)
    return me


class Fingers:
    def __init__(self, m, thin=1.0):
        me = capsule(m, R * thin)
        self.rows = [[put(me, name=f"finger_{s}{k}") for k in range(5)] for s in "lr"]
        self.moving = [o for row in self.rows for o in row]
        for o in self.moving:
            o.rotation_mode = "QUATERNION"
        self.sides = [1, 1]

    def put(self, i, shape, elbow, hand, head, raised):
        """i: 0 left, 1 right. shape: five of [angle, length] and [how far the thumb, and all of them, point up]."""
        d = (hand - elbow).normalized()
        across = d.cross(V((0, -1, 0)))
        if across.length < 0.25:  # it points at the camera
            across = UP - d * UP.dot(d)
        across.normalize()
        facing = (
            max(0.0, -d.y - 0.6) * 1.4
        )  # held out to the camera: turned up, else nothing is seen of it
        # the thumb is on top of a hand held out, and beside the head for one held up
        to = (UP + 0.8 * (head - hand).normalized()).dot(across)
        if abs(to) > 0.2:
            self.sides[i] = math.copysign(1, to)
        across = across * self.sides[i]
        for k, (o, (angle, long)) in enumerate(zip(self.rows[i], shape)):
            way = d * math.cos(angle) + across * math.sin(angle)
            if k == 4 and len(shape) > 5:
                way = way.lerp(UP, shape[5][0])
            elif k < 4 and long > 0.5:
                way = way.lerp(UP + across * math.sin(angle), min(0.6, facing))
            if len(shape) > 5 and shape[5][1] > 0:
                way = way.lerp(UP + across * math.sin(angle) * 0.6, shape[5][1])
            way.normalize()
            s = long * raised
            o.location = hand + way * HAND
            o.rotation_quaternion = way.to_track_quat("Z", "Y")
            thick = max(NONE, min(1.0, 3 * s))
            o.scale = (thick, thick, max(NONE, s))

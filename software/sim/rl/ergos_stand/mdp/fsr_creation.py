#!/usr/bin/env python3
# Copyright (c) 2026, ERGOS contributors.
# SPDX-License-Identifier: MIT

"""Spawn thin FSR collision pucks under each foot (startup event)."""

from __future__ import annotations

from pxr import Gf, UsdGeom, UsdPhysics, PhysxSchema
from .utils import find_link

FSR_LOCAL = {
    "left_foot": {
        "left_fsr_toe":  (0.06581, -0.05202, -0.01931),
        "left_fsr_heel": (-0.01633, -0.05202, -0.01931),
    },
    "right_foot": {
        "right_fsr_toe":  (-0.06627, -0.05202, -0.01931),
        "right_fsr_heel": (0.01539, -0.05202, -0.01931),
    },
}

RADIUS = 0.006   # Ø12 mm
HEIGHT = 0.005   # thin disc

def _add_cylinder(stage, parent_path, name: str, translate: tuple[float, float, float]):
    path = f"{parent_path}/{name}"
    if stage.GetPrimAtPath(path).IsValid():
        return path 

    cyl = UsdGeom.Cylinder.Define(stage, path)
    cyl.CreateRadiusAttr(RADIUS)
    cyl.CreateHeightAttr(HEIGHT)
    cyl.CreateAxisAttr("Z")
    UsdGeom.XformCommonAPI(cyl).SetTranslate(Gf.Vec3d(*translate))
    UsdPhysics.CollisionAPI.Apply(cyl.GetPrim())
    PhysxSchema.PhysxContactReportAPI.Apply(cyl.GetPrim())
    return path

def add_fsrs(stage, robot_root: str):
    """Startup: create left/right fsr_toe & fsr_heel colliders under each foot."""

    for foot_name, channels in FSR_LOCAL.items():
        foot_path = find_link(stage, robot_root, foot_name)
        if foot_path is None:
            print(f"[WARN] missing foot: {foot_name}")
            continue
        for fsr_name, xyz in channels.items():
            _add_cylinder(stage, foot_path, fsr_name, xyz)

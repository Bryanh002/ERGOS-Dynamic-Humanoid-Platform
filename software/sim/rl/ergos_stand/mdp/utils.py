#!/usr/bin/env python3
# Copyright (c) 2026, ERGOS contributors.
# SPDX-License-Identifier: MIT

from pxr import Usd

def find_link(stage, root: str, name: str):
    root_prim = stage.GetPrimAtPath(root)
    if not root_prim.IsValid():
        return None
    for p in Usd.PrimRange(root_prim):
        if p.GetName() == name and "Geometry" in str(p.GetPath()):
            return p.GetPath()
    return None
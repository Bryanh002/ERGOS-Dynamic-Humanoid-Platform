#!/usr/bin/env python3
# Copyright (c) 2026, ERGOS contributors.
# SPDX-License-Identifier: MIT

from itertools import combinations
from pxr import UsdPhysics
from .utils import find_link

GROUPS = {
    "left_leg": [
        "left_hip", "left_thigh", "left_shin", "left_ankle", "left_foot", "left_fsr_toe", "left_fsr_heel",
    ],
    "right_leg": [
        "right_hip", "right_thigh", "right_shin", "right_ankle", "right_foot", "right_fsr_toe", "right_fsr_heel",
    ],
    "left_arm": [
        "left_shoulder", "left_shoulder_bracket", "left_bicep", "left_forearm",
    ],
    "right_arm": [
        "right_shoulder", "right_shoulder_bracket", "right_bicep", "right_forearm",
    ],
}

def _filter_pair(stage, path_a, path_b):
    for path in (path_a, path_b):
        prim = stage.GetPrimAtPath(path)
        api = UsdPhysics.FilteredPairsAPI.Apply(prim)
        rel = api.CreateFilteredPairsRel()
        other = path_b if path == path_a else path_a
        targets = list(rel.GetTargets())
        if other not in targets:
            rel.AddTarget(other)

def apply_contact_filters(env, env_ids=None):
    
    stage = env.scene.stage
    for i in range(env.scene.num_envs):
        root = f"/World/envs/env_{i}/ERGOS"
        for link_names in GROUPS.values():
            paths = []
            for n in link_names:
                path = find_link(stage, root, n)
                if path is None:
                    print(f"[WARN] missing link env {i}: {n}")
                else:
                    paths.append(path)
            for a, b in combinations(paths, 2):
                _filter_pair(stage, a, b)


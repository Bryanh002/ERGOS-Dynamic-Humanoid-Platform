#!/usr/bin/env python3
# Copyright (c) 2026, ERGOS contributors.
# SPDX-License-Identifier: MIT


import torch
from isaaclab.managers import SceneEntityCfg


def _upright(env, asset_cfg: SceneEntityCfg) -> torch.Tensor:
    """1 when upright, near 0 when tipped."""
    asset = env.scene[asset_cfg.name]
    g = asset.data.projected_gravity_b
    tilt_sq = torch.sum(torch.square(g[:, :2]), dim=1)
    return torch.exp(-8.0 * tilt_sq)


def upright_joint_vel_l2(env, asset_cfg: SceneEntityCfg = SceneEntityCfg("robot")) -> torch.Tensor:
    asset = env.scene[asset_cfg.name]
    vel = asset.data.joint_vel[:, asset_cfg.joint_ids]
    return torch.sum(torch.square(vel), dim=1) * _upright(env, asset_cfg)


def pitch_symmetry_l1(env, asset_cfg: SceneEntityCfg = SceneEntityCfg("robot")) -> torch.Tensor:
    """Left and right pitch joints should match."""
    asset = env.scene[asset_cfg.name]
    names = asset.joint_names
    q = asset.data.joint_pos
    pairs = (
        ("joint_left_thigh_pitch", "joint_right_thigh_pitch"),
        ("joint_left_shin_pitch", "joint_right_shin_pitch"),
        ("joint_left_ankle_pitch", "joint_right_ankle_pitch"),
    )
    err = None
    for left, right in pairs:
        diff = torch.abs(q[:, names.index(left)] - q[:, names.index(right)])
        err = diff if err is None else err + diff
    return err
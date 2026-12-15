#!/usr/bin/env python3
# Copyright (c) 2026, ERGOS contributors.
# SPDX-License-Identifier: MIT

from __future__ import annotations
import torch
from isaaclab.envs import ManagerBasedRLEnv


def _fsr_in_contact(env: ManagerBasedRLEnv, threshold: float) -> torch.Tensor:
    """Returns (N, 4) bool — assumes sensor order matches 4 FSR prims."""
    sensor = env.scene.sensors["foot_fsrs"]
    f = sensor.data.net_normal_forces_w
    mag = torch.linalg.norm(f, dim=-1)
    return mag > threshold


def penalize_missing_fsr_contact(
    env: ManagerBasedRLEnv, threshold: float = 1.0
) -> torch.Tensor:
    """0 if all 4 contact, else ~1 (penalty weight is negative in cfg)."""
    in_c = _fsr_in_contact(env, threshold)
    all4 = in_c.all(dim=-1)
    return (~all4).float()


def reward_all_fsr_contact(
    env: ManagerBasedRLEnv, threshold: float = 1.0
) -> torch.Tensor:
    """1 if all 4 in contact this step, else 0."""
    in_c = _fsr_in_contact(env, threshold)
    return in_c.all(dim=-1).float()
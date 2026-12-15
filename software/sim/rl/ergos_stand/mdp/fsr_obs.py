#!/usr/bin/env python3
# Copyright (c) 2026, ERGOS contributors.
# SPDX-License-Identifier: MIT

import torch
from isaaclab.managers import SceneEntityCfg

def fsr_forces(
    env,
    sensor_cfg: SceneEntityCfg = SceneEntityCfg("foot_fsrs"),
    threshold: float = 1.0,
) -> torch.Tensor:
    sensor = env.scene.sensors[sensor_cfg.name]
    f = sensor.data.net_normal_forces_w
    return f.reshape(env.num_envs, -1)
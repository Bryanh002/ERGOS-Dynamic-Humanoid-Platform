#!/usr/bin/env python3
# Copyright (c) 2026, ERGOS contributors.
# SPDX-License-Identifier: MIT


import gymnasium as gym
from . import ergos_stand_env_cfg

gym.register(
    id="ErgosStand-v0",
    entry_point="isaaclab.envs:ManagerBasedRLEnv",
    disable_env_checker=True,
    kwargs={
        "env_cfg_entry_point": ergos_stand_env_cfg.ErgosStandEnvCfg,
        "rsl_rl_cfg_entry_point": f"{__name__}.agents.rsl_rl_ppo_cfg:ErgosStandPPORunnerCfg",
    },
)
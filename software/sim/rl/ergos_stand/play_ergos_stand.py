#!/usr/bin/env python3
# Copyright (c) 2026, ERGOS contributors.
# SPDX-License-Identifier: MIT
"""Smoke-test ErgosStand env in the GUI (zero / tiny random actions).

  uv run isaaclab -p /workspace/isaaclab/data_storage/ergos_sim/scripts/play_ergos_stand.py --num_envs 4
"""

from __future__ import annotations

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser(description="Play / smoke ErgosStand-v0")
parser.add_argument("--num_envs", type=int, default=4)
parser.add_argument("--enable_self_collisions", type=bool, default=True)
AppLauncher.add_app_launcher_args(parser)
args_cli = parser.parse_args()

app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

import torch  # noqa: E402
from isaaclab.envs import ManagerBasedRLEnv  # noqa: E402

# ensures gym.register runs (optional if using ManagerBasedRLEnv directly)
import ergos_stand  # noqa: E402, F401  # adjust sys.path / package name to how you mount rl/

from ergos_stand.ergos_stand_env_cfg import ErgosStandEnvCfg  # noqa: E402


def main():
    env_cfg = ErgosStandEnvCfg()
    env_cfg.scene.num_envs = args_cli.num_envs
    env_cfg.sim.device = args_cli.device

    env = ManagerBasedRLEnv(cfg=env_cfg)

    count = 0
    while simulation_app.is_running():
        with torch.inference_mode():
            if count % 500 == 0:
                env.reset()
                r = env.scene["robot"]
                print("-" * 60)
                print("[INFO] reset")
                print("RL quat", r.data.root_quat_w[0])
                print("RL pos ", r.data.root_pos_w[0])

            # hold default pose (zeros → default offset in JointPositionAction)
            actions = torch.zeros(env.action_space.shape, device=env.device)
            # optional jitter: actions = 0.1 * torch.randn_like(actions)

            obs, rew, terminated, truncated, info = env.step(actions)

            if count % 50 == 0:
                sensor = env.scene.sensors["foot_fsrs"]
                f = sensor.data.net_normal_forces_w[0]  # env 0
                print(f"[step {count}] rew0={rew[0].item():.3f}  FSR forces:\n{f}")

            count += 1

    env.close()


if __name__ == "__main__":
    main()
    simulation_app.close()
#!/usr/bin/env python3
# Copyright (c) 2026, ERGOS contributors.
# SPDX-License-Identifier: MIT
"""Play ErgosStand-v0 with a trained RSL-RL checkpoint (or zeros if none)."""

from __future__ import annotations

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser(description="Play ErgosStand-v0.")
parser.add_argument("--num_envs", type=int, default=4)
parser.add_argument("--checkpoint", type=str, default=None,
                    help="Path to model_*.pt (omit = zero actions)")
parser.add_argument("--realtime", action="store_true", default=False)
AppLauncher.add_app_launcher_args(parser)
args_cli, _ = parser.parse_known_args()

app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

import gymnasium as gym
import torch
from rsl_rl.runners import OnPolicyRunner

from isaaclab_rl.rsl_rl import RslRlVecEnvWrapper

import ergos_stand  # noqa: F401
from ergos_stand.ergos_stand_env_cfg import ErgosStandEnvCfg
from ergos_stand.agents.rsl_rl_ppo_cfg import ErgosStandPPORunnerCfg


def main():
    env_cfg = ErgosStandEnvCfg()
    env_cfg.scene.num_envs = args_cli.num_envs
    # optional: fewer pushes while watching
    # env_cfg.events.push_robot.interval_range_s = (4.0, 8.0)

    agent_cfg = ErgosStandPPORunnerCfg()

    env = gym.make("ErgosStand-v0", cfg=env_cfg)
    env = RslRlVecEnvWrapper(env, clip_actions=agent_cfg.clip_actions)

    policy = None
    if args_cli.checkpoint is not None:
        runner = OnPolicyRunner(
            env, agent_cfg.to_dict(), log_dir=None, device=agent_cfg.device
        )
        print(f"[INFO] Loading: {args_cli.checkpoint}")
        runner.load(args_cli.checkpoint)
        policy = runner.get_inference_policy(device=agent_cfg.device)
        print("[INFO] Inference policy ready", flush=True)

    obs = env.get_observations()
    print(f"[INFO] Entering loop, obs type={type(obs)}", flush=True)

    while simulation_app.is_running():
        with torch.inference_mode():
            actions = policy(obs)
            # debug once
            # print(actions.shape, float(actions.abs().mean()), flush=True)
            obs, _, dones, _ = env.step(actions)
            if hasattr(policy, "reset"):
                policy.reset(dones)


if __name__ == "__main__":
    main()
    simulation_app.close()
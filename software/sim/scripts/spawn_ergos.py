#!/usr/bin/env python3
# Copyright (c) 2026, ERGOS contributors.
# SPDX-License-Identifier: MIT
"""Spawn ERGOS in Isaac Lab using joint_actuators.yaml IdealPD groups.

Inside Lab:
  uv run isaaclab -p /workspace/isaaclab/data_storage/ergos_sim/scripts/spawn_ergos.py --viz kit

"""

from __future__ import annotations

import argparse
import traceback
from pathlib import Path

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser(description="ERGOS articulation bring-up (hold default pose).")
parser.add_argument("--free-root", action="store_true", help="Do not fix root link (robot can fall).")
parser.add_argument(
    "--reset-every",
    type=int,
    default=0,
    help="If >0, hard-reset joint state every N steps (debug only; 0 = never).",
)
AppLauncher.add_app_launcher_args(parser)
args_cli = parser.parse_args()

app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

import torch  # noqa: E402
import yaml  # noqa: E402

import isaaclab.sim as sim_utils  # noqa: E402
from isaaclab.actuators import IdealPDActuatorCfg  # noqa: E402
from isaaclab.assets import Articulation, ArticulationCfg  # noqa: E402
from isaaclab.sim import SimulationContext  # noqa: E402

ERGOS_SIM = Path("/workspace/isaaclab/data_storage/ergos_sim")
USD_PATH = ERGOS_SIM / "assets" / "ergos" / "usd" / "ergos.usda"
YAML_PATH = ERGOS_SIM / "configs" / "joint_actuators.yaml"

STIFFNESS = 40.0  # placeholder hold gains (stable once armature > 0)
DAMPING = 4.0
# Required for IdealPD at ~60 Hz.
ARMATURE = 0.01


def _as_torch(x):
    return x.torch if hasattr(x, "torch") else x


def load_actuators(yaml_path: Path) -> tuple[dict[str, IdealPDActuatorCfg], list[str]]:
    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    joints = data["joints"]
    expected = [j["joint_name"] for j in joints]

    buckets: dict[tuple[str, str], list[dict]] = {}
    for j in joints:
        buckets.setdefault((j["motor"], j["transmission"]), []).append(j)

    actuators: dict[str, IdealPDActuatorCfg] = {}
    for (motor, transmission), rows in buckets.items():
        key = f"{motor}_{transmission}".replace("-", "_")
        effort = float(rows[0]["joint_effort_limit_nm"])
        velocity = float(rows[0]["joint_velocity_limit_rad_s"])
        actuators[key] = IdealPDActuatorCfg(
            joint_names_expr=[r["joint_name"] for r in rows],
            actuator_effort_limit=effort,
            actuator_velocity_limit=velocity,
            stiffness=STIFFNESS,
            damping=DAMPING,
            armature=ARMATURE,
        )
    return actuators, expected


def compare_joints(robot: Articulation, expected: list[str]) -> None:
    actual = set(robot.joint_names)
    exp = set(expected)
    print("\n=== Joint name check ===")
    print(f"Lab has {len(actual)} joints; YAML expects {len(exp)}")
    for n in sorted(actual):
        mark = "OK" if n in exp else "EXTRA"
        print(f"  [{mark}] {n}")
    missing = sorted(exp - actual)
    if missing:
        print("Missing from Lab (YAML only):")
        for n in missing:
            print(f"  - {n}")
    if not missing and not (actual - exp):
        print("[OK] Exact match.")
    print("========================\n")


def make_spawn(usd_path: Path, fix_root: bool) -> sim_utils.UsdFileCfg:
    """Spawn USD only — no schema overrides (avoids Newton root attr errors)."""
    try:
        return sim_utils.UsdFileCfg(usd_path=str(usd_path), fix_root_link=fix_root)
    except TypeError:
        return sim_utils.UsdFileCfg(usd_path=str(usd_path))


def set_hold_targets(robot: Articulation, q_des: torch.Tensor) -> None:
    """Hold pose: q* = default, q̇* = 0 (Lab 3 actuator command API)."""
    qd_des = torch.zeros_like(q_des)
    try:
        robot.actuators.target_command.set_position_index(value=q_des)
        robot.actuators.target_command.set_velocity_index(value=qd_des)
    except Exception:
        # Fallback for older Lab
        if hasattr(robot, "set_joint_position_target"):
            robot.set_joint_position_target(q_des)
            if hasattr(robot, "set_joint_velocity_target"):
                robot.set_joint_velocity_target(qd_des)
        else:
            robot.set_joint_position_target_index(target=q_des)


def main() -> None:
    if not USD_PATH.is_file():
        raise FileNotFoundError(USD_PATH)
    if not YAML_PATH.is_file():
        raise FileNotFoundError(YAML_PATH)

    actuators, expected = load_actuators(YAML_PATH)
    print("[INFO] Actuator groups from YAML:")
    for name, cfg in actuators.items():
        print(f"  {name}: {cfg.joint_names_expr} (armature={ARMATURE})")

    sim = SimulationContext(sim_utils.SimulationCfg(device=args_cli.device))
    sim.set_camera_view([2.5, 2.5, 1.8], [0.0, 0.0, 0.9])

    sim_utils.GroundPlaneCfg().func("/World/defaultGroundPlane", sim_utils.GroundPlaneCfg())
    light = sim_utils.DomeLightCfg(intensity=3000.0, color=(0.75, 0.75, 0.75))
    light.func("/World/Light", light)

    fix_root = not args_cli.free_root
    robot_cfg = ArticulationCfg(
        prim_path="/World/ERGOS",
        spawn=make_spawn(USD_PATH, fix_root=fix_root),
        init_state=ArticulationCfg.InitialStateCfg(
            pos=(0.0, 0.0, 1.0),
            joint_pos={".*": 0.0},
            joint_vel={".*": 0.0},
        ),
        actuators=actuators,
    )
    robot = Articulation(robot_cfg)

    sim.reset()
    print("[INFO]: Setup complete..." + (" (root fixed)" if fix_root else " (free root)"))
    if hasattr(robot.data, "joint_armature"):
        print("[INFO] joint armature:", _as_torch(robot.data.joint_armature)[0])
    compare_joints(robot, expected)

    sim_dt = sim.get_physics_dt()
    count = 0
    while simulation_app.is_running():
        if args_cli.reset_every > 0 and count > 0 and count % args_cli.reset_every == 0:
            q = _as_torch(robot.data.default_joint_pos).clone()
            qd = _as_torch(robot.data.default_joint_vel).clone()
            if hasattr(robot, "write_joint_position_to_sim_index"):
                robot.write_joint_position_to_sim_index(position=q)
                robot.write_joint_velocity_to_sim_index(velocity=qd)
            elif hasattr(robot, "write_joint_state_to_sim"):
                robot.write_joint_state_to_sim(q, qd)
            robot.reset()
            print("[INFO] Reset")

        target = _as_torch(robot.data.default_joint_pos).clone()
        set_hold_targets(robot, target)

        robot.write_data_to_sim()
        sim.step()
        robot.update(sim_dt)
        count += 1


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
    finally:
        simulation_app.close()

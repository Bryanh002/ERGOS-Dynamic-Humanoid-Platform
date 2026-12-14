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
import math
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
parser.add_argument(
    "--print-every",
    type=int,
    default=60,
    help="Print IdealPD telemetry every N steps (0 = never). Default 60 ≈ 1s at 60Hz.",
)
parser.add_argument(
    "--kp",
    type=float,
    default=40.0,
    help="IdealPD stiffness (all groups).",
)
parser.add_argument(
    "--kd",
    type=float,
    default=4.0,
    help="IdealPD damping (all groups).",
)
AppLauncher.add_app_launcher_args(parser)
args_cli = parser.parse_args()

app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

import torch  # noqa: E402
import yaml  # noqa: E402
import omni.usd


import isaaclab.sim as sim_utils  # noqa: E402
from isaaclab.actuators import IdealPDActuatorCfg  # noqa: E402
from isaaclab.assets import Articulation, ArticulationCfg  # noqa: E402
from isaaclab.sim import SimulationContext  # noqa: E402
from itertools import combinations
from pxr import PhysxSchema, UsdPhysics, Sdf

ERGOS_SIM = Path("/workspace/isaaclab/data_storage/ergos_sim")
USD_PATH = ERGOS_SIM / "assets" / "ergos" / "usd" / "ergos.usda"
YAML_PATH = ERGOS_SIM / "configs" / "joint_actuators.yaml"

# Required for IdealPD at ~60 Hz. Placeholder; replace with J_rotor * gamma^2 later.
ARMATURE = 0.05
AMPLITUDE = 0.4
FREQ = 0.5

GROUPS = {
    "left_leg": [
        "left_hip", "left_thigh", "left_shin", "left_ankle", "left_foot",
    ],
    "right_leg": [
        "right_hip", "right_thigh", "right_shin", "right_ankle", "right_foot",
    ],
    "left_arm": [
        "left_shoulder", "left_shoulder_bracket", "left_bicep", "left_forearm",
    ],
    "right_arm": [
        "right_shoulder", "right_shoulder_bracket", "right_bicep", "right_forearm",
    ],
}



def _as_torch(x):
    return x.torch if hasattr(x, "torch") else x


def load_actuators(yaml_path: Path, kp: float, kd: float) -> tuple[dict[str, IdealPDActuatorCfg], list[str], dict[str, float]]:
    """Return actuator cfgs, expected names, and per-joint effort limit map."""
    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    joints = data["joints"]
    expected = [j["joint_name"] for j in joints]
    effort_by_name = {j["joint_name"]: float(j["joint_effort_limit_nm"]) for j in joints}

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
            stiffness=kp,
            damping=kd,
            armature=ARMATURE,
        )
    return actuators, expected, effort_by_name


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
        robot.actuators.target_command.set_effort_index(value=torch.zeros_like(q_des))
    except Exception:
        if hasattr(robot, "set_joint_position_target"):
            robot.set_joint_position_target(q_des)
            if hasattr(robot, "set_joint_velocity_target"):
                robot.set_joint_velocity_target(qd_des)
        else:
            robot.set_joint_position_target_index(target=q_des)


def print_idealpd_chart(
    step: int,
    names: list[str],
    q: torch.Tensor,
    qd: torch.Tensor,
    q_star: torch.Tensor,
    qd_star: torch.Tensor,
    tau_pred: torch.Tensor,
    computed: torch.Tensor | None,
    applied: torch.Tensor | None,
    effort_limits: list[float],
    kp: float,
    kd: float,
) -> None:
    """Human-readable IdealPD breakdown (env 0)."""
    print(
        f"\n=== IdealPD step={step}  τ = kp(q*-q)+kd(qd*-qd)  "
        f"kp={kp} kd={kd} ==="
    )
    hdr = (
        f"{'joint':28s} {'q':>7} {'q*':>7} {'e_pos':>7} "
        f"{'qd':>7} {'qd*':>5} {'e_vel':>7} "
        f"{'τ_pred':>8} {'τ_comp':>8} {'τ_app':>8} {'lim':>5} sat"
    )
    print(hdr)
    print("-" * len(hdr))
    for i, name in enumerate(names):
        qi = float(q[0, i])
        qsi = float(q_star[0, i])
        qdi = float(qd[0, i])
        qdsi = float(qd_star[0, i])
        e_pos = qsi - qi
        e_vel = qdsi - qdi
        tp = float(tau_pred[0, i])
        tc = float(computed[0, i]) if computed is not None else float("nan")
        ta = float(applied[0, i]) if applied is not None else float("nan")
        lim = effort_limits[i]
        sat = ""
        if applied is not None and lim > 0 and abs(ta) >= 0.98 * lim:
            sat = " SAT"
        print(
            f"{name:28s} {qi:+7.3f} {qsi:+7.3f} {e_pos:+7.3f} "
            f"{qdi:+7.3f} {qdsi:+5.1f} {e_vel:+7.3f} "
            f"{tp:+8.3f} {tc:+8.3f} {ta:+8.3f} {lim:5.2f}{sat}"
        )
    if computed is not None:
        diff = (tau_pred - computed).abs().max().item()
        print(f"[check] max |τ_pred - τ_computed| = {diff:.4f}  (≈0 means IdealPD matches formula)")
    print()


def main() -> None:
    if not USD_PATH.is_file():
        raise FileNotFoundError(USD_PATH)
    if not YAML_PATH.is_file():
        raise FileNotFoundError(YAML_PATH)

    kp = float(args_cli.kp)
    kd = float(args_cli.kd)
    actuators, expected, effort_by_name = load_actuators(YAML_PATH, kp, kd)
    print("[INFO] Actuator groups from YAML:")
    for name, cfg in actuators.items():
        print(f"  {name}: {cfg.joint_names_expr} (kp={kp} kd={kd} armature={ARMATURE})")

    sim = SimulationContext(sim_utils.SimulationCfg(device=args_cli.device))
    sim.set_camera_view([2.5, 2.5, 1.8], [0.0, 0.0, 0.9])

    sim_utils.GroundPlaneCfg().func("/World/defaultGroundPlane", sim_utils.GroundPlaneCfg())
    light = sim_utils.DomeLightCfg(intensity=3000.0, color=(0.75, 0.75, 0.75))
    light.func("/World/Light", light)

    fix_root = not args_cli.free_root
    robot_cfg = ArticulationCfg(
        prim_path="/World/ERGOS",
        spawn=sim_utils.UsdFileCfg(
            usd_path=str(USD_PATH),
            # no fix_root_link here if it fights artic_props
            articulation_props=sim_utils.ArticulationRootPropertiesCfg(
                enabled_self_collisions=True,
            ),
        ),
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

    names = list(robot.joint_names)
    j = names.index("joint_left_hip_yaw")
    k = names.index("joint_left_thigh_pitch")
    i = names.index("joint_left_ankle_roll")
    effort_limits = [effort_by_name.get(n, float("nan")) for n in names]
    print("[INFO] IdealPD law: τ = kp*(q*-q) + kd*(qd*-qd) + τ_ff, then clip to effort limit")
    print(f"[INFO] Holding default_joint_pos with qd*=0; print every {args_cli.print_every} steps")

    sim_dt = sim.get_physics_dt()
    count = 0

    stage = omni.usd.get_context().get_stage()

    def find_link(name: str):
        for p in stage.Traverse():
            if p.GetName() == name and "Geometry" in str(p.GetPath()):
                # prefer the rigid/link xform, not a Mesh child named the same
                if p.GetTypeName() in ("Xform", ""):
                    return p.GetPath()
        return None

    def filter_pair(path_a, path_b):
        for path in (path_a, path_b):
            prim = stage.GetPrimAtPath(path)
            api = UsdPhysics.FilteredPairsAPI.Apply(prim)
            rel = api.CreateFilteredPairsRel()
            other = path_b if path == path_a else path_a
            targets = list(rel.GetTargets())
            if other not in targets:
                rel.AddTarget(other)

    for group_name, link_names in GROUPS.items():
        paths = []
        for n in link_names:
            path = find_link(n)
            if path is None:
                print(f"[WARN] missing link: {n}")
            else:
                paths.append(path)
                print(f"[OK] {group_name}: {n} -> {path}")
        for a, b in combinations(paths, 2):
            filter_pair(a, b)
        print(f"[INFO] filtered {len(list(combinations(paths, 2)))} pairs in {group_name}")
    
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

        t = count * sim_dt

        # State BEFORE command (same-step IdealPD identity)
        q = _as_torch(robot.data.joint_pos)
        qd = _as_torch(robot.data.joint_vel)
        q_des = _as_torch(robot.data.default_joint_pos).clone()
        qd_des = torch.zeros_like(q_des)


        if count >= 250:
            q_des[0, j] = -0.5
            q_des[0, i] = -0.5
            q_des[0, k] = AMPLITUDE * math.sin(2.0 * math.pi * FREQ * t)

            qd_des[0, k] = AMPLITUDE * (2.0 * math.pi * FREQ) * math.cos(2.0 * math.pi * FREQ * t)


        tau_pred = kp * (q_des - q) + kd * (qd_des - qd)

        set_hold_targets(robot, q_des)
        robot.write_data_to_sim()

        computed = applied = None
        try:
            computed = _as_torch(robot.actuators.computed_effort)
            applied = _as_torch(robot.actuators.applied_effort)
        except Exception:
            pass

        if args_cli.print_every > 0 and (count % args_cli.print_every == 0):
            # Prefer live command buffers if present
            try:
                q_star = _as_torch(robot.actuators.target_command.position)
                qd_star = _as_torch(robot.actuators.target_command.velocity)
            except Exception:
                q_star, qd_star = q_des, qd_des
            print_idealpd_chart(
                step=count,
                names=names,
                q=q,
                qd=qd,
                q_star=q_star,
                qd_star=qd_star,
                tau_pred=tau_pred,
                computed=computed,
                applied=applied,
                effort_limits=effort_limits,
                kp=kp,
                kd=kd,
            )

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
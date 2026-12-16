#!/usr/bin/env python3
# Copyright (c) 2026, ERGOS contributors.
# SPDX-License-Identifier: MIT

#Base Imports
import yaml
from pathlib import Path

#Isaac Lab Imports
import isaaclab.sim as sim_utils
from isaaclab.sim.spawners.from_files import spawn_from_usd
from isaaclab.actuators import IdealPDActuatorCfg
from isaaclab.assets import ArticulationCfg
from pxr import Usd, Gf, UsdGeom

from ..mdp.fsr_creation import add_fsrs

ERGOS_SIM = Path("/workspace/isaaclab/data_storage/ergos_sim")
USD = ERGOS_SIM / "assets/ergos/usd/ergos.usda"
YAML = ERGOS_SIM / "configs/joint_actuators.yaml"

RL_STIFFNESS = 40.0
RL_DAMPING = 4.0
RL_ARMATURE = 0.05

def _ensure_chassis_upright(stage, robot_root: str):
    # robot_root like /World/envs/env_0/ERGOS
    chassis = stage.GetPrimAtPath(f"{robot_root}/Geometry/base/chassis")
    if not chassis.IsValid():
        print(f"[WARN] no chassis under {robot_root}")
        return
    xf = UsdGeom.XformCommonAPI(chassis)
    xf.SetRotate(Gf.Vec3f(90.0, 0.0, 0.0))

#Custom spawner with hook
def spawn_ergos_with_sensors(prim_path: str, cfg: sim_utils.UsdFileCfg, *args, **kwargs) -> Usd.Prim:

    prim = spawn_from_usd(prim_path, cfg, *args, **kwargs)
    stage = prim.GetStage()
    root = str(prim_path)
    _ensure_chassis_upright(stage, root)
    add_fsrs(stage, str(prim_path))

    return prim

def load_idealPD_actuators() -> dict[str, IdealPDActuatorCfg]:
    """
    Utilizes `joint_actuators.yaml` as ground truth actuator information to load and set actuator configurations
    
    Returns: Actuator cfgs.
    """

    data = yaml.safe_load(YAML.read_text(encoding="utf-8"))
    joints = data["joints"]

    buckets: dict[tuple[str, str], list[dict]] = {}
    for j in joints:
        buckets.setdefault((j["motor"], j["transmission"]), []).append(j)

    actuators: dict[str, IdealPDActuatorCfg] = {}
    for (motor, transmission), rows in buckets.items():
        key = f"{motor}_{transmission}".replace("-","_")
        effort = float(rows[0]["joint_effort_limit_nm"])
        velocity = float(rows[0]["joint_velocity_limit_rad_s"])

        actuators[key] = IdealPDActuatorCfg(
            joint_names_expr=[r["joint_name"] for r in rows],
            actuator_effort_limit=effort,
            actuator_velocity_limit=velocity,
            stiffness=RL_STIFFNESS,
            damping=RL_DAMPING,
            armature=RL_ARMATURE,
        )

    return actuators

def ergos_articulation_cfg(enable_self_collisions: bool = True) -> ArticulationCfg:
    """
    Sets the robot's configurations
    """

    actuators = load_idealPD_actuators()
    print("[INFO] Actuator Groups:")
    for name, cfg in actuators.items():
        print(f"    {name}: {cfg.joint_names_expr} (kp={RL_STIFFNESS} kd={RL_DAMPING} armature={RL_ARMATURE})")

    #Create and return robot config
    robot_cfg = ArticulationCfg(
        prim_path="{ENV_REGEX_NS}/ERGOS",
        spawn=sim_utils.UsdFileCfg(
            func=spawn_ergos_with_sensors,
            usd_path=str(USD),
            activate_contact_sensors=True,
            articulation_props=sim_utils.ArticulationRootPropertiesCfg(
                enabled_self_collisions=enable_self_collisions,
            ),
        ),
        init_state=ArticulationCfg.InitialStateCfg(
            pos=(0.0, 0.0, 0.4),
            joint_pos={
                "joint_.*_thigh_pitch": 0.35,
                "joint_.*_shin_pitch": -0.70,
                "joint_.*_ankle_pitch": 0.35,
                "joint_.*_hip_yaw": 0.0,
                "joint_.*_ankle_roll": 0.0,
                "joint_neck_.*": 0.0,
                "joint_.*_shoulder_.*": 0.0,
                "joint_.*_bicep_.*": 0.0,
                "joint_.*_forearm_.*": 0.0,
            },
            joint_vel={".*": 0.0},
        ),
        actuators=actuators,
    )

    return robot_cfg

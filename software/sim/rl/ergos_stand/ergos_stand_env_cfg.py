#!/usr/bin/env python3
# Copyright (c) 2026, ERGOS contributors.
# SPDX-License-Identifier: MIT


import isaaclab.sim as sim_utils
from isaaclab.envs import ManagerBasedRLEnvCfg
from isaaclab.sim import SimulationCfg
import isaaclab.envs.mdp as mdp
from isaaclab.envs.mdp import JointPositionActionCfg
from isaaclab.assets import AssetBaseCfg
from isaaclab.scene import InteractiveSceneCfg
from isaaclab.utils import configclass
from isaaclab.sensors import ContactSensorCfg
from isaaclab.utils.noise import UniformNoiseCfg as Unoise
from isaaclab.managers import SceneEntityCfg
from isaaclab.managers import ObservationGroupCfg as ObsGroup
from isaaclab.managers import ObservationTermCfg as ObsTerm
from isaaclab.managers import EventTermCfg as EventTerm
from isaaclab.managers import RewardTermCfg as RewTerm
from isaaclab.managers import TerminationTermCfg as DoneTerm


from .robots.ergos_cfg import ergos_articulation_cfg
from .mdp.contact_filters import apply_contact_filters
from .mdp.fsr_rewards import reward_all_fsr_contact, penalize_missing_fsr_contact
from .mdp.fsr_obs import fsr_forces
from .mdp.idle_rewards import upright_joint_vel_l2, pitch_symmetry_l1


@configclass
class ErgosStandSceneCfg(InteractiveSceneCfg):
    """Simulation scene configuration"""

    ground = AssetBaseCfg(
        prim_path="/World/ground",
        spawn=sim_utils.GroundPlaneCfg(),
    )

    light = AssetBaseCfg(
        prim_path="/World/light",
        spawn=sim_utils.DomeLightCfg(
            intensity=3000.0,
            color=(0.75, 0.75, 0.75),
        ),
    )

    robot = ergos_articulation_cfg()

    foot_fsrs = ContactSensorCfg(
        prim_path="{ENV_REGEX_NS}/ERGOS/Geometry/base/.*_foot",
        history_length=3,
        track_air_time=True,
        force_threshold=1.0,
    )


@configclass
class ErgosStandActionsCfg:
    """Policy Outputs"""

    joint_pos = JointPositionActionCfg(
        asset_name="robot",
        joint_names=[".*"],
        scale=0.25,
        use_default_offset=True,
    )


@configclass
class ErgosStandObsCfg:
    """Policy Observations"""

    @configclass
    class PolicyCfg(ObsGroup):
        """What the actor/critic sees each step."""

        joint_pos = ObsTerm(
            func=mdp.joint_pos_rel,
            noise=Unoise(n_min=-0.01, n_max=0.01),
        )

        # joint velocities
        joint_vel = ObsTerm(
            func=mdp.joint_vel_rel,
            noise=Unoise(n_min=-0.1, n_max=0.1),
        )

        base_lin_vel = ObsTerm(
            func=mdp.base_lin_vel,
            noise=Unoise(n_min=-0.05, n_max=0.05),
            history_length=4,
            flatten_history_dim=True,
        )

        # previous four actions
        actions = ObsTerm(
            func=mdp.last_action,
            history_length=4,
            flatten_history_dim=True,
        )

        # virtual IMU
        base_ang_vel = ObsTerm(
            func=mdp.base_ang_vel,
            noise=Unoise(n_min=-0.05, n_max=0.05),
            history_length=4,
            flatten_history_dim=True,
        )

        projected_gravity = ObsTerm(
            func=mdp.projected_gravity,
            noise=Unoise(n_min=-0.02, n_max=0.02),
            history_length=4,
            flatten_history_dim=True,
        )

        fsr_forces = ObsTerm(
            func=fsr_forces,
            params={"sensor_cfg": SceneEntityCfg("foot_fsrs")},
        )

        def __post_init__(self):
            self.enable_corruption = True
            self.concatenate_terms = True

    policy: PolicyCfg = PolicyCfg()


@configclass
class ErgosStandEventCfg:
    """Randomization / disturbances over the episode."""

    apply_contact_filters = EventTerm(
        func=apply_contact_filters, 
        mode="startup"
    )

    # --- on reset (every new episode) ---
    reset_base = EventTerm(
        func=mdp.reset_root_state_uniform,
        mode="reset",
        params={
            "pose_range": {
                "x": (-0.05, 0.05),
                "y": (-0.05, 0.05),
                "yaw": (-0.2, 0.2),
            },
            "velocity_range": {
                "x": (0.0, 0.0),
                "y": (0.0, 0.0),
                "z": (0.0, 0.0),
                "roll": (0.0, 0.0),
                "pitch": (0.0, 0.0),
                "yaw": (0.0, 0.0),
            },
            "asset_cfg": SceneEntityCfg("robot"),
        },
    )

    reset_robot_joints = EventTerm(
        func=mdp.reset_joints_by_scale,
        mode="reset",
        params={
            "position_range": (0.9, 1.1),
            "velocity_range": (0.0, 0.0),
            "asset_cfg": SceneEntityCfg("robot"),
        },
    )

    push_robot = EventTerm(
        func=mdp.push_by_setting_velocity,
        mode="interval",
        interval_range_s=(3, 7),
        params={
            "velocity_range": {
                "x": (-0.825, 0.825),
                "y": (-0.585, 0.585),
            },
            "asset_cfg": SceneEntityCfg("robot"),
        },
    )


@configclass
class ErgosStandRewardsCfg:
    """Dense shaping for stand / recover-from-push."""

    is_alive = RewTerm(func=mdp.is_alive, weight=1.0)

    flat_orientation_l2 = RewTerm(
        func=mdp.flat_orientation_l2,
        weight=-4.0,
    )

    """
    lin_vel_xy_l2 = RewTerm(
        func=mdp.lin_vel_xy_l2,
        weight=-0.5,
        params={"asset_cfg": SceneEntityCfg("robot")},
    )
    """

    ang_vel_xy_l2 = RewTerm(
        func=mdp.ang_vel_xy_l2,
        weight=-0.05,
        params={"asset_cfg": SceneEntityCfg("robot")},
    )

    action_rate_l2 = RewTerm(func=mdp.action_rate_l2, weight=-0.01)

    joint_deviation_ankle_roll = RewTerm(
        func=mdp.joint_deviation_l1,
        weight=-0.05,
        params={
            "asset_cfg": SceneEntityCfg(
                "robot",
                joint_names=["joint_.*_ankle_roll"],
            )
        },
    )

    joint_deviation_legs = RewTerm(
        func=mdp.joint_deviation_l1,
        weight=-0.2,
        params={
            "asset_cfg": SceneEntityCfg(
                "robot",
                joint_names=[
                    "joint_.*_hip_yaw",
                    "joint_.*_thigh_pitch",
                    "joint_.*_shin_pitch",
                    "joint_.*_ankle_pitch"],
            )
        },
    )

    joint_deviation_arms = RewTerm(
        func=mdp.joint_deviation_l1,
        weight=-0.05,
        params={
            "asset_cfg": SceneEntityCfg(
                "robot",
                joint_names=[
                    "joint_neck_.*",
                    "joint_.*_shoulder_.*",
                    "joint_.*_bicep_.*",
                    "joint_.*_forearm_.*",
                ],
            )
        },
    )

    no_fsr_contact = RewTerm(
        func=penalize_missing_fsr_contact,
        weight=-0.5,
        params={"threshold": 1.0},
    )
    all_fsr_contact = RewTerm(
        func=reward_all_fsr_contact,
        weight=0.5,
        params={"threshold": 1.0},
    )

    upright_joint_vel = RewTerm(
        func=upright_joint_vel_l2,
        weight=-0.005,
        params={"asset_cfg": SceneEntityCfg("robot")},
    )

    pitch_symmetry = RewTerm(
        func=pitch_symmetry_l1,
        weight=-0.10,
        params={"asset_cfg": SceneEntityCfg("robot")},
    )

    is_terminated = RewTerm(func=mdp.is_terminated, weight=-100.0)


@configclass
class ErgosStandTerminationsCfg:
    "When to end the episode"

    time_out = DoneTerm(func=mdp.time_out, time_out=True)

    bad_orientation = DoneTerm(
        func=mdp.bad_orientation,
        params={
            "limit_angle": 1.1,
            "asset_cfg": SceneEntityCfg("robot"),
        },
    )

    root_height = DoneTerm(
        func=mdp.root_height_below_minimum,
        params={
            "minimum_height": 0.08,
            "asset_cfg": SceneEntityCfg("robot"),
        },
    )


@configclass
class ErgosStandEnvCfg(ManagerBasedRLEnvCfg):
    scene = ErgosStandSceneCfg(num_envs=4096, env_spacing=4.0)
    observations = ErgosStandObsCfg()
    actions = ErgosStandActionsCfg()
    events = ErgosStandEventCfg()
    rewards = ErgosStandRewardsCfg()
    terminations = ErgosStandTerminationsCfg()

    def __post_init__(self):
        self.decimation = 4
        self.episode_length_s = 20.0
        self.sim.dt = 0.005
        self.sim.render_interval = self.decimation
        self.viewer.eye = (2.5, 2.5, 1.5)
from pathlib import Path
from isaaclab.app import AppLauncher
import argparse

parser = argparse.ArgumentParser()
AppLauncher.add_app_launcher_args(parser)
args = parser.parse_args()
app_launcher = AppLauncher(args)
simulation_app = app_launcher.app

from isaaclab.sim.converters import UrdfConverter, UrdfConverterCfg

URDF = Path("/workspace/isaaclab/data_storage/ergos_sim/assets/ergos/urdf/ergos.urdf")
OUT = Path("/workspace/isaaclab/data_storage/ergos_sim/assets/ergos/usd_new")
OUT.mkdir(parents=True, exist_ok=True)

cfg = UrdfConverterCfg(
    asset_path=str(URDF),
    usd_dir=str(OUT),
    fix_base=False,
    merge_fixed_joints=False,
    force_usd_conversion=True,
    collision_from_visuals=True,
    collision_type="Convex Hull",
    self_collision=True,
    joint_drive=UrdfConverterCfg.JointDriveCfg(
        gains=UrdfConverterCfg.JointDriveCfg.PDGainsCfg(stiffness=0.0, damping=0.0),
        target_type="none",
    ),
)
conv = UrdfConverter(cfg)
print("Generated:", conv.usd_path)
simulation_app.close()

#!/usr/bin/env python3
# Copyright (c) 2026, ERGOS contributors.
# SPDX-License-Identifier: MIT
"""Reconvert ERGOS URDF → USD after Option B Z-up bake.

Run inside Isaac Lab (mounted ergos_sim):

  uv run isaaclab -p /workspace/isaaclab/data_storage/ergos_sim/scripts/convert_ergos_urdf.py

Then in ArticulationCfg use Lab-3 XYZW identity (no world tip):

  init_state=ArticulationCfg.InitialStateCfg(
      pos=(0.0, 0.0, 1.0),
      rot=(0.0, 0.0, 0.0, 1.0),
      joint_pos={".*": 0.0},
      joint_vel={".*": 0.0},
  )

If upside-down after convert, set urdf base_to_chassis to
rpy="-1.57079632679 0 0" and reconvert.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser(description="Convert ERGOS URDF to USD (Option B Z-up).")
parser.add_argument(
    "--urdf",
    type=Path,
    default=Path("/workspace/isaaclab/data_storage/ergos_sim/assets/ergos/urdf/ergos.urdf"),
)
parser.add_argument(
    "--usd",
    type=Path,
    default=Path("/workspace/isaaclab/data_storage/ergos_sim/assets/ergos/usd/ergos.usda"),
)
parser.add_argument(
    "--no-merge-joints",
    action="store_true",
    help="Keep fixed joints in USD (Option A).",
)
AppLauncher.add_app_launcher_args(parser)
args_cli = parser.parse_args()

app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

from isaaclab.sim.converters import UrdfConverter, UrdfConverterCfg  # noqa: E402


def main() -> None:
    urdf = args_cli.urdf
    usd = args_cli.usd
    if not urdf.is_file():
        raise FileNotFoundError(urdf)

    usd.parent.mkdir(parents=True, exist_ok=True)
    merge = not args_cli.no_merge_joints

    # Build kwargs only with fields this Lab build accepts.
    kw: dict = {
        "asset_path": str(urdf),
        "usd_dir": str(usd.parent),
        "usd_file_name": usd.name,
        "force_usd_conversion": True,
        "merge_fixed_joints": merge,
        "fix_base": False,
        "self_collision": False,
    }
    fields = getattr(UrdfConverterCfg, "__dataclass_fields__", {})
    if "collision_from_visuals" in fields:
        kw["collision_from_visuals"] = True
    if "collider_type" in fields:
        kw["collider_type"] = "convex_hull"
    elif "collision_type" in fields:
        kw["collision_type"] = "convex_hull"

    cfg = UrdfConverterCfg(**kw)
    print(f"[INFO] URDF: {urdf}")
    print(f"[INFO] USD:  {usd}")
    print(f"[INFO] merge_fixed_joints={merge}")
    UrdfConverter(cfg)
    print("[INFO] Done. Set init_state.rot=(0,0,0,1) XYZW — no +90° world tip.")


if __name__ == "__main__":
    main()
    simulation_app.close()

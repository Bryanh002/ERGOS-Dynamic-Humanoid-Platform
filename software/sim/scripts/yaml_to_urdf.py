#!/usr/bin/env python3
# Copyright (c) 2026, ERGOS contributors.
# SPDX-License-Identifier: MIT
"""Apply joint_actuators.yaml soft limits (+ effort/vel) onto a URDF.

YAML is the source of truth for the workspace and actuator caps.
This rewrites each matching revolute joint's <limit lower upper effort velocity>.

Example (from repo root):

  python3 software/sim/scripts/apply_yaml_limits_to_urdf.py \\
    --yaml software/sim/configs/joint_actuators.yaml \\
    --urdf mechanical/ERGOS_V1.4/URDF/Final_Robot_Assembly/urdf/Final_Robot_Assembly_modified.urdf \\
    --dry-run

  python3 software/sim/scripts/apply_yaml_limits_to_urdf.py \\
    --yaml software/sim/configs/joint_actuators.yaml \\
    --urdf mechanical/ERGOS_V1.4/URDF/Final_Robot_Assembly/urdf/Final_Robot_Assembly_modified.urdf \\
    --in-place

After a real write: re-export / re-convert URDF → USD so Isaac Lab sees the new limits.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml


def _local(tag: str) -> str:
    """Strip XML namespace if present: {ns}limit -> limit."""
    return tag.split("}")[-1] if "}" in tag else tag


def load_joint_limits(yaml_path: Path) -> dict[str, dict[str, float]]:
    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    out: dict[str, dict[str, float]] = {}
    for row in data["joints"]:
        name = row["joint_name"]
        low = row.get("soft_position_limit_low_rad")
        high = row.get("soft_position_limit_high_rad")
        if low is None or high is None:
            raise SystemExit(
                f"{name}: soft_position_limit_low/high_rad must be set (got {low!r}, {high!r})"
            )
        low_f, high_f = float(low), float(high)
        if low_f > high_f:
            raise SystemExit(f"{name}: low ({low_f}) > high ({high_f})")
        out[name] = {
            "lower": low_f,
            "upper": high_f,
            "effort": float(row["joint_effort_limit_nm"]),
            "velocity": float(row["joint_velocity_limit_rad_s"]),
        }
    return out


def find_limit_elem(joint_elem: ET.Element) -> ET.Element | None:
    for child in joint_elem:
        if _local(child.tag) == "limit":
            return child
    return None


def apply_limits(
    urdf_path: Path,
    limits: dict[str, dict[str, float]],
) -> tuple[ET.ElementTree, list[str], list[str]]:
    # Preserve comments as best-effort: ElementTree drops comments on write.
    # For this SolidWorks URDF that is acceptable; we keep a .bak on --in-place.
    tree = ET.parse(urdf_path)
    root = tree.getroot()

    updated: list[str] = []
    missing_in_urdf: list[str] = []
    seen: set[str] = set()

    for elem in root.iter():
        if _local(elem.tag) != "joint":
            continue
        name = elem.attrib.get("name")
        if not name or name not in limits:
            continue
        lim = find_limit_elem(elem)
        if lim is None:
            lim = ET.SubElement(elem, "limit")
        vals = limits[name]
        lim.set("lower", f"{vals['lower']:.6g}")
        lim.set("upper", f"{vals['upper']:.6g}")
        lim.set("effort", f"{vals['effort']:.6g}")
        lim.set("velocity", f"{vals['velocity']:.6g}")
        updated.append(name)
        seen.add(name)

    for name in limits:
        if name not in seen:
            missing_in_urdf.append(name)

    return tree, updated, missing_in_urdf


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--yaml", type=Path, required=True, help="joint_actuators.yaml")
    p.add_argument("--urdf", type=Path, required=True, help="Input URDF path")
    p.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Write to this path (default: <urdf>.yaml_limits.urdf unless --in-place)",
    )
    p.add_argument("--in-place", action="store_true", help="Overwrite URDF (writes .bak first)")
    p.add_argument("--dry-run", action="store_true", help="Print planned changes only")
    args = p.parse_args()

    if not args.yaml.is_file():
        print(f"YAML not found: {args.yaml}", file=sys.stderr)
        return 1
    if not args.urdf.is_file():
        print(f"URDF not found: {args.urdf}", file=sys.stderr)
        return 1
    if args.in_place and args.out is not None:
        print("Use either --in-place or --out, not both.", file=sys.stderr)
        return 1

    limits = load_joint_limits(args.yaml)
    tree, updated, missing = apply_limits(args.urdf, limits)

    print(f"YAML joints: {len(limits)}")
    print(f"URDF joints updated: {len(updated)}")
    for name in updated:
        v = limits[name]
        print(
            f"  {name}: lower={v['lower']:.4f} upper={v['upper']:.4f} "
            f"effort={v['effort']:.4f} velocity={v['velocity']:.4f}"
        )
    if missing:
        print("In YAML but not found in URDF:")
        for name in missing:
            print(f"  - {name}")

    if args.dry_run:
        print("[dry-run] no files written")
        return 0 if not missing else 2

    if args.in_place:
        bak = args.urdf.with_suffix(args.urdf.suffix + ".bak")
        shutil.copy2(args.urdf, bak)
        out_path = args.urdf
        print(f"Backup: {bak}")
    else:
        out_path = args.out or args.urdf.with_name(args.urdf.stem + ".yaml_limits.urdf")

    # URDF is fine without XML declaration styling; keep UTF-8
    tree.write(out_path, encoding="utf-8", xml_declaration=True)
    print(f"Wrote: {out_path}")
    print("Next: convert this URDF → USD and point Lab at the new asset.")
    return 0 if not missing else 2


if __name__ == "__main__":
    raise SystemExit(main())

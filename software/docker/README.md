# ERGOS Docker (Isaac Sim + Isaac Lab)

Pinned orchestration for GPU Docker on Ubuntu. Isaac Sim and Isaac Lab stay in their official images/repos; this folder only stores **pins**, **mounts**, and **one-command launchers** for the ERGOS sim tree.

| Pin | Value |
| --- | --- |
| Isaac Sim image | `nvcr.io/nvidia/isaac-sim:6.1.0` |
| Isaac Lab ref | `v3.0.0-EA` (matches Sim 6.1) |
| Container user | `1234:1234` (NVIDIA rootless default) |
| ERGOS mount | `software/sim` → `/ergos_sim` (Sim) or `.../data_storage/ergos_sim` (Lab) |

## Layout

```
software/docker/
  .env.example                 # copy to .env
  prepare-cache.sh             # mkdir + chown 1234 + ACL on software/sim
  open-sim.sh                  # windowed Isaac Sim
  enter-lab.sh                 # Isaac Lab base via container.py
  compose.yml                  # optional Compose mirror of open-sim
  isaaclab.compose.override.yml
software/sim/                  # assets + scenes (mounted into containers)
  assets/ergos/{urdf,usd,meshes}
  scenes/                      # e.g. flat_v0.usda
  sensors/                     # later: IMU / FSR / camera configs
```

## Host prerequisites

1. Ubuntu 24.04, NVIDIA driver, `nvidia-smi` works.
2. Docker Engine + NVIDIA Container Toolkit (`docker run --rm --gpus all ... nvidia-smi`).
3. Your user in the `docker` group (`newgrp docker` after `usermod`).
4. NGC login once: `docker login nvcr.io`
5. Optional but recommended: `sudo apt install acl` (for `setfacl` on `software/sim`).

## One-time setup

```bash
cd software/docker
cp .env.example .env
# edit ISAACLAB_ROOT if needed
./prepare-cache.sh
```

Pull Sim (large):

```bash
docker pull nvcr.io/nvidia/isaac-sim:6.1.0
```

Clone Isaac Lab at the pinned tag:

```bash
./enter-lab.sh setup-clone
```

## Open Isaac Sim (windowed GUI)

```bash
./open-sim.sh
```

Inside the app: **File → Open** → `/ergos_sim/scenes/flat_v0.usda`.

Useful variants:

```bash
./open-sim.sh --shell          # bash only, then: ./isaac-sim.sh
./open-sim.sh -- --reset-user  # extra Kit args after --
```

Notes:

- Use **`./isaac-sim.sh`**, not `./runapp.sh` (streaming app).
- If texture-cache errors return, re-run `./prepare-cache.sh` (cache must be owned by `1234`).
- Prefer saving under `/ergos_sim/scenes/` (ACL’d for uid 1234). Fallback: save to `/tmp`, then `cp` on the host.

## Enter Isaac Lab

```bash
./enter-lab.sh                 # start base + enter
./enter-lab.sh stop
```

Inside Lab:

```bash
nvidia-smi
ls /workspace/isaaclab/data_storage/ergos_sim
uv run isaaclab -p scripts/tutorials/00_sim/create_empty.py --viz kit
```

Convert URDF → USD (example):

```bash
uv run isaaclab -p scripts/tools/convert_urdf.py \
  /workspace/isaaclab/data_storage/ergos_sim/assets/ergos/urdf/ergos.urdf \
  /workspace/isaaclab/data_storage/ergos_sim/assets/ergos/usd/ergos.usda
```

## Compose (optional)

`compose.yml` mirrors `open-sim.sh` mounts. Scripts are the supported path; Compose is there if you prefer declarative config.

```bash
cp .env.example .env
# set ERGOS_SIM_HOST to an absolute path in .env
./prepare-cache.sh
xhost +local:
HOST_GID="$(id -g)" ERGOS_SIM_HOST="$(realpath ../sim)" \
  docker compose --env-file .env run --rm isaac-sim
```

## Permissions cheatsheet

Isaac Sim runs as **uid 1234**. Host dirs it writes must allow that user:

```bash
./prepare-cache.sh
# or nuclear reset of stale caches:
# sudo rm -rf ~/docker/isaac-sim && ./prepare-cache.sh
```

## What this is not

- Not a full ROS 2 Jazzy stack yet (add later; Lab `ros2` profile historically tracked Humble).
- Does not vendor Isaac Lab or Isaac Sim binaries into git.
- `software/sim/sensors/` is reserved for later sensor configs — not required for `flat_v0`.

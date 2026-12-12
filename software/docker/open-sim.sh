#!/usr/bin/env bash
# Open windowed Isaac Sim with ERGOS software/sim mounted at /ergos_sim.
#
# Usage:
#   ./open-sim.sh              # launch ./isaac-sim.sh (local GUI)
#   ./open-sim.sh --shell      # bash only; run ./isaac-sim.sh yourself
#   ./open-sim.sh -- <kit args...>
#
# Prefer ./isaac-sim.sh over ./runapp.sh — runapp.sh defaults to streaming in 6.1.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
[[ -f "${SCRIPT_DIR}/.env" ]] && source "${SCRIPT_DIR}/.env"

IMAGE="${ISAAC_SIM_IMAGE:-nvcr.io/nvidia/isaac-sim:6.1.0}"
CACHE_ROOT="${ISAAC_SIM_CACHE_ROOT:-${HOME}/docker/isaac-sim}"
CONTAINER_NAME="${ISAAC_SIM_CONTAINER:-ergos-isaac-sim}"
ERGOS_SIM_HOST="${ERGOS_SIM_HOST:-$(cd "${SCRIPT_DIR}/../sim" && pwd)}"
OPEN_STAGE="${ERGOS_OPEN_STAGE:-}"
HOST_GID="$(id -g)"

SHELL_ONLY=0
KIT_ARGS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --shell)
      SHELL_ONLY=1
      shift
      ;;
    --)
      shift
      KIT_ARGS+=("$@")
      break
      ;;
    *)
      KIT_ARGS+=("$1")
      shift
      ;;
  esac
done

if [[ ! -d "${ERGOS_SIM_HOST}" ]]; then
  echo "ERGOS sim dir missing: ${ERGOS_SIM_HOST}" >&2
  echo "Create software/sim or set ERGOS_SIM_HOST in software/docker/.env" >&2
  exit 1
fi

"${SCRIPT_DIR}/prepare-cache.sh"

if ! command -v docker >/dev/null 2>&1; then
  echo "docker not found" >&2
  exit 1
fi

if ! docker info >/dev/null 2>&1; then
  echo "Cannot talk to Docker. Is the daemon up, and is your user in the docker group?" >&2
  echo "  sudo usermod -aG docker \"\$USER\" && newgrp docker" >&2
  exit 1
fi

if [[ ! -d /tmp/.X11-unix ]]; then
  echo "No /tmp/.X11-unix — need an X11/Wayland session for windowed Sim." >&2
  exit 1
fi

xhost +local: >/dev/null 2>&1 || true

# Drop a stale container with the same name (e.g. previous non --rm run).
docker rm -f "${CONTAINER_NAME}" >/dev/null 2>&1 || true

COMMON_ARGS=(
  --name "${CONTAINER_NAME}"
  --rm
  -it
  --gpus all
  --network=host
  -e ACCEPT_EULA=Y
  -e PRIVACY_CONSENT=Y
  -e "DISPLAY=${DISPLAY:-}"
  -e OMNI_USER="${OMNI_USER:-admin}"
  -e OMNI_PASS="${OMNI_PASS:-admin}"
  --group-add "${HOST_GID}"
  -v "${CACHE_ROOT}/cache/main:/isaac-sim/.cache:rw"
  -v "${CACHE_ROOT}/cache/computecache:/isaac-sim/.nv/ComputeCache:rw"
  -v "${CACHE_ROOT}/cache/kit:/isaac-sim/kit/cache:rw"
  -v "${CACHE_ROOT}/logs:/isaac-sim/.nvidia-omniverse/logs:rw"
  -v "${CACHE_ROOT}/config:/isaac-sim/.nvidia-omniverse/config:rw"
  -v "${CACHE_ROOT}/data:/isaac-sim/.local/share/ov/data:rw"
  -v "${CACHE_ROOT}/pkg:/isaac-sim/.local/share/ov/pkg:rw"
  -v "${HOME}/.cache/ov/hub:/var/cache/hub:rw"
  -v "${ERGOS_SIM_HOST}:/ergos_sim:rw"
  -v /tmp/.X11-unix:/tmp/.X11-unix:rw
  -u 1234:1234
  --entrypoint bash
)

if [[ -f "${HOME}/.Xauthority" ]]; then
  COMMON_ARGS+=(-v "${HOME}/.Xauthority:/isaac-sim/.Xauthority:rw")
fi

echo "Image:     ${IMAGE}"
echo "Sim mount: ${ERGOS_SIM_HOST} -> /ergos_sim"
echo "Cache:     ${CACHE_ROOT}"

if [[ "${SHELL_ONLY}" -eq 1 ]]; then
  exec docker run "${COMMON_ARGS[@]}" "${IMAGE}"
fi

# Default: windowed full app. ignoreOpeningSceneOnStartup avoids reopening a
# broken stage after a crash. Pass ERGOS_OPEN_STAGE to open a stage instead.
if [[ -n "${OPEN_STAGE}" ]]; then
  LAUNCH=(./isaac-sim.sh "${OPEN_STAGE}")
else
  LAUNCH=(./isaac-sim.sh --/app/file/ignoreOpeningSceneOnStartup=1)
fi
if [[ ${#KIT_ARGS[@]} -gt 0 ]]; then
  LAUNCH+=("${KIT_ARGS[@]}")
fi

# Use exec-form via bash -c with properly quoted args.
quoted=()
for a in "${LAUNCH[@]}"; do
  quoted+=("$(printf '%q' "$a")")
done
exec docker run "${COMMON_ARGS[@]}" "${IMAGE}" -lc "${quoted[*]}"

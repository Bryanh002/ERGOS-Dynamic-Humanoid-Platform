#!/usr/bin/env bash
# Start / enter the Isaac Lab base container (official docker/container.py).
#
# Isaac Lab is cloned separately — this repo only pins the expected ref and
# mounts ERGOS software/sim into the Lab workspace via compose override.
#
# Usage:
#   ./enter-lab.sh              # start base (if needed) then enter
#   ./enter-lab.sh start        # start only
#   ./enter-lab.sh stop         # stop
#   ./enter-lab.sh setup-clone  # clone Isaac Lab at the pinned ref
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
[[ -f "${SCRIPT_DIR}/.env" ]] && source "${SCRIPT_DIR}/.env"

ISAACLAB_ROOT="${ISAACLAB_ROOT:-${HOME}/workspaces/IsaacLab}"
ISAACLAB_REF="${ISAACLAB_REF:-v3.0.0-EA}"
ISAACLAB_REPO="${ISAACLAB_REPO:-https://github.com/isaac-sim/IsaacLab.git}"
ERGOS_SIM_HOST="${ERGOS_SIM_HOST:-$(cd "${SCRIPT_DIR}/../sim" && pwd)}"
ERGOS_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
OVERRIDE_SRC="${SCRIPT_DIR}/isaaclab.compose.override.yml"
OVERRIDE_DST="${ISAACLAB_ROOT}/docker/docker-compose.ergos.yml"

cmd="${1:-enter}"

setup_clone() {
  if [[ -d "${ISAACLAB_ROOT}/.git" ]]; then
    echo "Isaac Lab already present at ${ISAACLAB_ROOT}"
    git -C "${ISAACLAB_ROOT}" fetch --tags origin
    git -C "${ISAACLAB_ROOT}" checkout "${ISAACLAB_REF}"
  else
    mkdir -p "$(dirname "${ISAACLAB_ROOT}")"
    git clone --branch "${ISAACLAB_REF}" --depth 1 "${ISAACLAB_REPO}" "${ISAACLAB_ROOT}"
  fi
  echo "Checked out ${ISAACLAB_REF} in ${ISAACLAB_ROOT}"
}

link_override() {
  if [[ ! -f "${OVERRIDE_SRC}" ]]; then
    echo "Missing ${OVERRIDE_SRC}" >&2
    exit 1
  fi
  mkdir -p "${ISAACLAB_ROOT}/docker"
  # Render ERGOS paths into the override dropped next to Isaac Lab's compose.
  sed \
    -e "s|__ERGOS_SIM_HOST__|${ERGOS_SIM_HOST}|g" \
    -e "s|__ERGOS_ROOT__|${ERGOS_ROOT}|g" \
    "${OVERRIDE_SRC}" > "${OVERRIDE_DST}"
  echo "Wrote Lab compose override: ${OVERRIDE_DST}"
  echo "  mounts ${ERGOS_SIM_HOST} -> /workspace/isaaclab/data_storage/ergos_sim"
}

require_lab() {
  if [[ ! -x "${ISAACLAB_ROOT}/docker/container.py" ]] && [[ ! -f "${ISAACLAB_ROOT}/docker/container.py" ]]; then
    echo "Isaac Lab not found at ${ISAACLAB_ROOT}" >&2
    echo "Run: ${SCRIPT_DIR}/enter-lab.sh setup-clone" >&2
    exit 1
  fi
}

case "${cmd}" in
  setup-clone)
    setup_clone
    link_override
    ;;
  start)
    require_lab
    link_override
    # --files paths are relative to IsaacLab/docker/ (compose cwd).
    (cd "${ISAACLAB_ROOT}" && ./docker/container.py start base --files docker-compose.ergos.yml)
    ;;
  stop)
    require_lab
    (cd "${ISAACLAB_ROOT}" && ./docker/container.py stop base)
    ;;
  enter)
    require_lab
    link_override
    # --files merges our ERGOS volume mount into the Lab base service.
    (cd "${ISAACLAB_ROOT}" && ./docker/container.py start base --files docker-compose.ergos.yml)
    (cd "${ISAACLAB_ROOT}" && ./docker/container.py enter base)
    ;;
  *)
    echo "Unknown command: ${cmd}" >&2
    echo "Usage: $0 [enter|start|stop|setup-clone]" >&2
    exit 1
    ;;
esac

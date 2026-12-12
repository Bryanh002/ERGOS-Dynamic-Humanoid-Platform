#!/usr/bin/env bash
# Create Isaac Sim host cache dirs and hand them to container uid 1234.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
[[ -f "${SCRIPT_DIR}/.env" ]] && source "${SCRIPT_DIR}/.env"

CACHE_ROOT="${ISAAC_SIM_CACHE_ROOT:-${HOME}/docker/isaac-sim}"
SIM_UID="${ISAAC_SIM_UID:-1234}"
SIM_GID="${ISAAC_SIM_GID:-1234}"

ERGOS_SIM_HOST="${ERGOS_SIM_HOST:-$(cd "${SCRIPT_DIR}/../sim" && pwd)}"

dirs=(
  "${CACHE_ROOT}/cache/main"
  "${CACHE_ROOT}/cache/computecache"
  "${CACHE_ROOT}/cache/kit"
  "${CACHE_ROOT}/logs"
  "${CACHE_ROOT}/config"
  "${CACHE_ROOT}/data"
  "${CACHE_ROOT}/pkg"
  "${HOME}/.cache/ov/hub"
  "${ERGOS_SIM_HOST}/scenes"
)

echo "Preparing Isaac Sim cache under ${CACHE_ROOT} (owner ${SIM_UID}:${SIM_GID})"
mkdir -p "${dirs[@]}"

if command -v setfacl >/dev/null 2>&1; then
  # Keep host ownership on ERGOS sim, but let container uid 1234 write scenes/assets.
  setfacl -R -m "u:${SIM_UID}:rwx" "${ERGOS_SIM_HOST}" || true
  setfacl -R -d -m "u:${SIM_UID}:rwx" "${ERGOS_SIM_HOST}" || true
  setfacl -R -d -m "u:$(id -u):rwx" "${ERGOS_SIM_HOST}" || true
else
  echo "setfacl not found — install with: sudo apt install acl"
  echo "Falling back to chmod a+rwX on ${ERGOS_SIM_HOST}"
  chmod -R a+rwX "${ERGOS_SIM_HOST}" || true
fi

if [[ "$(id -u)" -eq 0 ]]; then
  chown -R "${SIM_UID}:${SIM_GID}" "${CACHE_ROOT}" "${HOME}/.cache/ov/hub"
else
  if ! chown -R "${SIM_UID}:${SIM_GID}" "${CACHE_ROOT}" "${HOME}/.cache/ov/hub" 2>/dev/null; then
    echo "Need sudo to chown cache dirs to ${SIM_UID}:${SIM_GID}"
    sudo chown -R "${SIM_UID}:${SIM_GID}" "${CACHE_ROOT}" "${HOME}/.cache/ov/hub"
  fi
fi

echo "Done."
echo "  cache: ${CACHE_ROOT}"
echo "  sim:   ${ERGOS_SIM_HOST}  ->  /ergos_sim"

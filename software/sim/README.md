# ERGOS simulation assets

Host tree mounted into Docker:

| Host | Isaac Sim | Isaac Lab |
| --- | --- | --- |
| `software/sim` | `/ergos_sim` | `/workspace/isaaclab/data_storage/ergos_sim` |

```
assets/ergos/
  urdf/          # sim-ready URDF (Z-up base frame)
  meshes/        # STL meshes referenced by the URDF
  usd/           # converted USD (ergos.usda + payloads/)
scenes/          # stages (flat_v0.usda, …)
sensors/         # reserved for IMU / FSR / camera configs
```

Launchers and pins live in [`../docker/`](../docker/).

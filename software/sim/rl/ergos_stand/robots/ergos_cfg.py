from pathlib import Path

ERGOS_SIM = Path("/workspace/isaaclab/data_storage/ergos_sim")
USD = ERGOS_SIM / "assets/ergos/usd/ergos.usda"
YAML = ERGOS_SIM / "configs/joint_actuators.yaml"

RL_STIFFNESS = 40.0
RL_DAMPING = 4.0
RL_ARMATURE = 0.05

def ergos_articulation_cfg():
    """TODO: return ArticulationCfg
    - IdealPD from YAML, armature=0.05
    - free root (fix_root_link=False)
    - enabled_self_collisions=True
    - standing joint defaults (0s OK if that stands)
    """
    raise NotImplementedError
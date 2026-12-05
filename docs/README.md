# Documentation

This directory is the source of truth for project documentation.

- [`architecture.md`](architecture.md) describes the initial system boundaries.
- [`development.md`](development.md) explains how to build and test the project.
- [`../modules/learning/go2/README.md`](../modules/learning/go2/README.md)
  explains Go2 RL training, simulation playback, and policy export.
- [`decisions/`](decisions/README.md) contains architecture decision records.
- [`decisions/0001-use-mujoco-first-simulator.md`](decisions/0001-use-mujoco-first-simulator.md)
  selects the first simulation engine.
- [`decisions/0002-use-cyclonedds-first-communication-provider.md`](decisions/0002-use-cyclonedds-first-communication-provider.md)
  selects the first node communication provider.
- [`decisions/0003-use-unitree-mjlab-for-go2-policy-training.md`](decisions/0003-use-unitree-mjlab-for-go2-policy-training.md)
  selects the first quadruped learning stack.

Documentation for a single module should live in that module. Cross-cutting
documentation belongs here.

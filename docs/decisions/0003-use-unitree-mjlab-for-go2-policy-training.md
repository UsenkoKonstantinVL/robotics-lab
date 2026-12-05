# 0003: Use Unitree RL Mjlab for Go2 policy training

- Status: accepted
- Date: 2026-12-05

## Context

The first quadruped experiment needs a reproducible RL policy training path
using established frameworks and Unitree Go2 for simulation testing. MuJoCo is
already the selected first physics engine. Implementing a new PPO trainer or
quadruped task would duplicate existing work before the framework has a control
runtime that can consume its results.

## Decision

Use the official Unitree RL Mjlab Go2 flat velocity-tracking task with mjlab,
MuJoCo Warp, and RSL-RL PPO. Pin the upstream source revision and use its exact
runtime dependency pins in a dedicated Python environment. Keep training
dependencies outside the base C++ development image and public framework APIs.

Add a small launcher under `modules/learning/go2/` for setup, GPU checks, a short
training smoke run, full training, and Go2 simulation playback. Use upstream's
ONNX export instead of implementing another exporter. Keep checkpoints,
resolved configuration, metadata, and source revision together.

Training steps execute directly in the learning framework. DDS belongs in the
eventual system integration path, not in the parallel training loop. Upstream
simulation playback is the initial policy test; Robotics Lab controller and
transport validation remain separate milestones.

## Alternatives considered

- Isaac Lab with RSL-RL: established Go2 tasks, but adds a second simulator stack
  alongside the selected MuJoCo engine.
- MuJoCo Playground: an established learning stack, but Unitree's integration
  already supplies the requested Go2 task and simulation/deployment examples.
- A custom Gymnasium task and PPO implementation: increases task, reward,
  actuator, and trainer maintenance before demonstrating a concrete need.

## Consequences

- Reuse a working Go2 model, task, randomization, rewards, and PPO implementation.
- GPU training has its own hardware, driver, and Python requirements; the C++
  test suite stays runnable without installing ML packages.
- Upstream model and task assets retain their licenses in the fetched checkout.
- Pinned source and dependencies limit accidental training-contract changes;
  numerical reproducibility across GPU architectures is not guaranteed.
- Playback and training do not establish robustness or hardware readiness.
- A Robotics Lab policy consumer must preserve observation order, normalization,
  phase, joint ordering, action scaling, actuator dynamics, and timing, and be
  validated against upstream before DDS or hardware system tests.

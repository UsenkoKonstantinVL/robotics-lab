# Go2 policy training

Train and test a Unitree Go2 flat-terrain velocity-tracking policy using the
official [Unitree RL Mjlab](https://github.com/unitreerobotics/unitree_rl_mjlab)
implementation. It supplies the robot model, task, rewards, randomization,
RSL-RL PPO training, playback, and ONNX export. Robotics Lab supplies a small
launcher and an isolated, pinned workspace.

The first task is `Unitree-GO2-Flat`. This path tests policies in the upstream
Go2 simulation. Integrating the exported policy with Robotics Lab's controller
and DDS system is subsequent work; the scalar car-control example cannot run
this policy.

## Requirements

- Linux, Git, and Python 3.10–3.13 with `venv` and pip; Python 3.11 is recommended.
- Internet access for the initial checkout and package installation.
- An NVIDIA GPU and driver compatible with the pinned PyTorch and Warp builds.
  Upstream recommends driver 550 or newer. Verify actual compatibility with
  `doctor` and `smoke`; driver version alone does not establish compatibility.
- A display for the native playback viewer, or the browser viewer on a GPU server.

The training environment is separate from the C++ development container.
Training does not require ROS, Cyclone DDS, or the Unitree hardware SDK. CPU
playback can be requested with `--device cpu`, but must be verified on the
target machine. The standard training path requires CUDA.

## Setup and first test

Run from the repository root:

```bash
python3 modules/learning/go2/go2.py setup --python python3.11
python3 modules/learning/go2/go2.py doctor
python3 modules/learning/go2/go2.py smoke
```

If Python 3.11 is unavailable, select another supported interpreter using
`--python`. Setup creates `build/learning/go2/upstream` and
`build/learning/go2/venv`. It fetches the revision in `upstream.json` and
installs upstream's exact direct and transitive dependency pins. The selected
stack is mjlab 1.6.0, MuJoCo/MuJoCo Warp 3.11.0, RSL-RL 5.4.2, and PyTorch 2.9.1.
Fetched source and generated files stay in the ignored build directory.

`doctor` exercises CUDA operations in PyTorch and Warp and checks Go2 task
registration. `smoke` runs two PPO iterations with 32 parallel environments,
saving checkpoints and exporting ONNX through the same upstream runner as a
full run. This checks the pipeline, not locomotion quality. First execution
also compiles Warp kernels and can take longer than subsequent executions.

Inspect the resulting run under:

```text
build/learning/go2/upstream/logs/rsl_rl/go2_smoke/<timestamp>/
├── model_*.pt
├── policy.onnx
└── params/
    ├── env.yaml
    └── agent.yaml
```

Do not remove this workspace with a build cleanup if you need its checkpoints.
For a durable location, pass `--workspace /path/to/go2-workspace` **before the
subcommand**, consistently for setup, doctor, smoke, train, and play.

## Train

```bash
python3 modules/learning/go2/go2.py train
```

The default uses 4096 environments, seed 42, TensorBoard, and the upstream Go2
PPO configuration (10001 iterations). Arguments after `--` override upstream
settings without editing the pinned source:

```bash
python3 modules/learning/go2/go2.py train -- \
  --env.scene.num-envs 1024 \
  --agent.max-iterations 1000 \
  --agent.run-name go2_baseline

python3 modules/learning/go2/go2.py train -- --help
```

Reduce the environment count if GPU memory is insufficient. A short run is
useful for checking the pipeline; it is not an assurance of a walking policy.
For multiple GPUs, upstream accepts `--gpu-ids '[0, 1]'` after `--`.

Run directories are under
`build/learning/go2/upstream/logs/rsl_rl/go2_velocity/<timestamp>/`.
To inspect TensorBoard locally:

```bash
build/learning/go2/venv/bin/tensorboard \
  --logdir build/learning/go2/upstream/logs/rsl_rl
```

Resume a specific run (substitute the actual timestamp directory):

```bash
python3 modules/learning/go2/go2.py train -- \
  --agent.resume True \
  --agent.load-run '2026-12-05_12-00-00_go2_baseline' \
  --agent.load-checkpoint 'model_1000.pt' \
  --agent.max-iterations 1000
```

Upstream interprets max iterations on resume as additional iterations.

## Test the trained policy on Go2

Substitute the real run directory and checkpoint filename:

```bash
python3 modules/learning/go2/go2.py play \
  --checkpoint build/learning/go2/upstream/logs/rsl_rl/go2_velocity/RUN/model_1000.pt
```

Playback uses one simulated Go2 and the native viewer. On a remote GPU server:

```bash
python3 modules/learning/go2/go2.py play \
  --checkpoint /path/to/run/model_1000.pt -- --viewer viser
```

Connect to the address printed by Viser through an SSH tunnel as appropriate.
Playback is an interactive inspection, not a quantitative acceptance test.
The upstream play configuration disables observation corruption and external
pushes and changes command ranges. Robustness tests must explicitly restore
those conditions in a future evaluation harness.

## Export and handoff

Upstream writes `policy.onnx` next to the checkpoints each time the runner
saves. It includes actor inference and normalization and is annotated with
environment metadata. It is overwritten by subsequent saves: archive it with
the corresponding most recent checkpoint, not an arbitrary earlier checkpoint.

Keep the **whole run directory**, `upstream.json`, and the training command
together. The ONNX file alone is not a controller interface. A consumer must
match the saved observation order/history, normalization, command and phase
semantics, joint/actuator order, default joint positions, action scaling,
actuator gains and effort limits, and control period.

The pinned Go2 flat task uses joint-position offsets, scale 0.25, a 5 ms
physics timestep, and decimation 4 (50 Hz policy updates). The actor includes
angular velocity, projected gravity, velocity commands, gait phase, relative
joint positions/velocities, and previous actions. Preserve the resolved saved
configuration and ONNX metadata rather than reconstructing these values from
assumed conventions. Rough-terrain policies use additional terrain observations
and need their own input contract.

Before Robotics Lab system testing, implement a consumer for this contract and
compare its observations and actions against upstream playback on identical
states. The existing 500 ms timeout-to-zero behavior belongs to the car example
and is not a Go2 fault-handling strategy.

## Revisions and verification

The launcher refuses a different upstream revision or tracked source changes.
To experiment with task changes, create and review a new pinned upstream
revision and use a fresh workspace. Updating a pin requires repeating setup,
doctor, smoke, playback, and controller-contract validation.

Launcher tests require only Python and Git:

```bash
python3 -B -m unittest discover -s modules/learning/go2/tests -v
```

They also run under `ctest --preset dev`. They verify process invocation,
checkpoint paths, and revision isolation without GPU dependencies. GPU physics,
PPO, ONNX export, and trained locomotion require the separate smoke and full
training/playback runs above.

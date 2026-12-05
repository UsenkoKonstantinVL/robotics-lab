#!/usr/bin/env python3
"""Run the pinned Unitree Go2 training workflow in an isolated workspace."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


MODULE = Path(__file__).resolve().parent
DEFAULT_WORKSPACE = MODULE.parents[2] / "build" / "learning" / "go2"
UPSTREAM = json.loads((MODULE / "upstream.json").read_text())


def run(command: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(command, check=True, **kwargs)


def verify_checkout(source: Path) -> None:
    revision = run(
        ["git", "-C", str(source), "rev-parse", "HEAD"],
        capture_output=True, text=True,
    ).stdout.strip()
    if revision != UPSTREAM["revision"]:
        raise ValueError(f"Upstream revision mismatch: {revision}")
    dirty = run(
        ["git", "-C", str(source), "status", "--porcelain", "--untracked-files=no"],
        capture_output=True, text=True,
    ).stdout.strip()
    if dirty:
        raise ValueError("Upstream has tracked changes; use a fresh --workspace.")


def setup(workspace: Path, python: str) -> None:
    version = run(
        [python, "-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"],
        capture_output=True, text=True,
    ).stdout.strip()
    if version not in {"3.10", "3.11", "3.12", "3.13"}:
        raise ValueError("Upstream requires Python 3.10–3.13; Python 3.11 is recommended.")
    workspace.mkdir(parents=True, exist_ok=True)
    source = workspace / "upstream"
    if not source.exists():
        run(["git", "clone", "--filter=blob:none", "--no-checkout", "--sparse",
             UPSTREAM["repository"], str(source)])
        run(["git", "-C", str(source), "sparse-checkout", "set",
             "scripts", "src", "requirements"])
        run(["git", "-C", str(source), "fetch", "--depth", "1", "origin",
             UPSTREAM["revision"]])
        run(["git", "-C", str(source), "checkout", "--detach", UPSTREAM["revision"]])
    verify_checkout(source)
    environment = workspace / "venv"
    if not environment.exists():
        run([python, "-m", "venv", str(environment)])
    interpreter = str(environment / "bin" / "python")
    # setup.py consumes upstream's exact direct and transitive runtime pins.
    run([interpreter, "-m", "pip", "install", "-e", str(source)])
    run([interpreter, "-m", "pip", "check"])
    print(f"Ready. Run: {sys.executable} {Path(__file__).resolve()} "
          f"--workspace {workspace} doctor", flush=True)


def runtime(workspace: Path) -> tuple[Path, str, dict[str, str]]:
    source = workspace / "upstream"
    interpreter = workspace / "venv" / "bin" / "python"
    if not interpreter.is_file() or not (source / ".git").exists():
        raise ValueError("Training environment is missing; run setup first.")
    verify_checkout(source)
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(source)
    return source, str(interpreter), environment


def doctor(workspace: Path) -> None:
    source, interpreter, environment = runtime(workspace)
    run([interpreter, "-c", """
import importlib.metadata as metadata
import torch
import warp as wp
for name in ('mjlab', 'mujoco', 'mujoco-warp', 'rsl-rl-lib', 'torch', 'warp-lang'):
    print(f'{name}={metadata.version(name)}', flush=True)
if not torch.cuda.is_available():
    raise SystemExit('CUDA is unavailable. Check the GPU, driver, and PyTorch build.')
print(f'GPU: {torch.cuda.get_device_name(0)}', flush=True)
print(f'Compute capability: {torch.cuda.get_device_capability(0)}', flush=True)
print(f'PyTorch architectures: {torch.cuda.get_arch_list()}', flush=True)
# Exercise both backends rather than accepting device discovery alone.
print(f'PyTorch CUDA allocation: {torch.ones(1, device="cuda:0").sum().item()}', flush=True)
wp.init()
wp.zeros(1, dtype=wp.float32, device='cuda:0')
wp.synchronize()
import mjlab.tasks
import src.tasks
from mjlab.tasks.registry import list_tasks
assert 'Unitree-GO2-Flat' in list_tasks(), 'Go2 flat task is missing'
print('Go2 task registered; run smoke to exercise physics, PPO, and ONNX export.')
"""], cwd=source, env=environment)


def launch(workspace: Path, command: str, extra: list[str], checkpoint: Path | None) -> None:
    source, interpreter, environment = runtime(workspace)
    if command == "play":
        if checkpoint is None or not checkpoint.is_file():
            raise ValueError("play requires --checkpoint pointing to an existing model_*.pt.")
        arguments = ["--checkpoint-file", str(checkpoint.resolve()),
                     "--num-envs", "1", "--viewer", "native"]
        script = "play.py"
    else:
        script = "train.py"
        arguments = ["--env.scene.num-envs", "4096", "--agent.seed", "42",
                     "--agent.logger", "tensorboard"]
        if command == "smoke":
            arguments = ["--env.scene.num-envs", "32", "--agent.seed", "42",
                         "--agent.max-iterations", "2", "--agent.save-interval", "1",
                         "--agent.experiment-name", "go2_smoke",
                         "--agent.logger", "tensorboard"]
        environment.setdefault("MUJOCO_GL", "egl")
    run([interpreter, str(source / "scripts" / script), UPSTREAM["task"],
         *arguments, *extra], cwd=source, env=environment)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=DEFAULT_WORKSPACE)
    commands = parser.add_subparsers(dest="command", required=True)
    install = commands.add_parser("setup", help="Fetch pinned upstream and install its runtime.")
    install.add_argument("--python", default=sys.executable)
    commands.add_parser("doctor", help="Check CUDA backends and Go2 task registration.")
    commands.add_parser("smoke", help="Run two PPO iterations with 32 Go2 environments.")
    commands.add_parser("train", help="Train the upstream Go2 flat locomotion task.")
    play = commands.add_parser("play", help="Test a trained Go2 checkpoint in simulation.")
    play.add_argument("--checkpoint", type=Path, required=True)
    # Only arguments following an explicit -- are passed to upstream.
    arguments = list(sys.argv[1:] if argv is None else argv)
    separator = arguments.index("--") if "--" in arguments else len(arguments)
    args = parser.parse_args(arguments[:separator])
    extra = arguments[separator + 1:]
    if extra and args.command in {"setup", "doctor"}:
        parser.error("setup and doctor do not accept upstream arguments")
    workspace = args.workspace.expanduser().resolve()
    try:
        if args.command == "setup":
            setup(workspace, args.python)
        elif args.command == "doctor":
            doctor(workspace)
        else:
            checkpoint = getattr(args, "checkpoint", None)
            launch(workspace, args.command, extra,
                   checkpoint.expanduser() if checkpoint is not None else None)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Go2 workflow failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

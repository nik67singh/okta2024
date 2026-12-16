"""
Console-script entry point for running load_distributed.py from an installed
tdi_ai_testing package.

Usage:
    tdi-load-distributed run    [args...]
    tdi-load-distributed setup  [args...]
    tdi-load-distributed generate-files
    tdi-load-distributed help   [command]
"""
from pathlib import Path
import shutil
import subprocess

from tdi_ai_testing.performance.load_distributed import main as _main
import sys

_MODES = ["run", "setup", "generate-files", "help"]

_HELP = {
    "run": """\
tdi-load-distributed run \
    --agent <agent_name>
    --subnet subnet-aaa111 subnet-bbb222 \
    --sg sg-xxxxxxxxxxxx

Optionally, add --phases x,y,z (i.e. 1 or 1,2 or 1,3) to run only some
of the phases defined in the load profile.

Launches the ECS Fargate load distributed test against the given agent.

The following parameters are taken from the Locust load profile:
    agent.slug
    agent.host
    auth.*
    queries_source
    reporting.bucket

The Locust load profile MUST be created to run this test.
Per-environment configuration is not supported; the environments
field will be ignored.
The Locust framework is already included. To set up the 
profile, run:
    tdi-locust generate-files

The config specifically needed for ECS Fargate runs is not included 
in the load profile template. To set it up, append the following to the 
load profile, and edit as needed:
ecs_distributed_only:
    distributed_phases:
        - name: warmup
          workers: 10
          duration_s: 300
        - name: moderate
          workers: 50
          duration_s: 300
        - name: peak
          workers: 100
          duration_s: 300
    prefix: ecs-distributed-results
""",
    "setup": """\
tdi-load-distributed setup --agent <agent_name>

Builds and pushes the image. Necessary when the load worker is 
changed.

To set up the infrastructure (must be executed once before
running the first test), run:
    PERFORMANCE_BASE_DIR=path/to/load_worker.py \
    tdi-load-distributed setup --agent <agent_name> --setup-infra
""",
    "generate-files": """\
tdi-load-distributed generate-files

Generates the template file for setting up testing:
    load_worker.py

Note that this is NOT the only file needed to set up testing.
Files also used by the Locust framework are needed.
For more instructions, run:
    tdi-load-distributed run help
"""
}

def _run_main(args: list) -> None:
    sys.argv = ["load_distributed.py", *args]
    _main()

def _run_help(args: list) -> None:
    if args:
        command = args[0]
        if command not in _MODES:
            sys.exit(f"✗ unknown command {command!r} — usage: tdi-locust {{{'|'.join(_MODES)}}} [args...]")
        text = _HELP.get(command)
        if text is None:
            sys.exit(f"tdi-locust {command}: no detailed help written yet.")
        print(text)
        sys.exit(0)

    print(f"Usage: tdi-load-distributed {{{'|'.join(_MODES)}}} [args...]")
    print("Run `tdi-locust help <command>` for details on a specific command.")
    sys.exit(0)

def _run_setup(args: list) -> None:
    script = Path(__file__).parent / "setup.sh"
    result = subprocess.run(["bash", str(script), *args])
    sys.exit(result.returncode)

def _run_generate_files(args: list) -> None:
    try:
        shutil.copy(Path(__file__).parent / "load_worker_template.py", "load_worker.py")
    except Exception as e:
        print(f"✗ could not create template file: {e}")
        sys.exit(1)

    sys.exit(0)


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in _MODES:
        sys.exit(f"Usage: tdi-load-distributed {{{'|'.join(_MODES)}}} [args...]")

    mode, args = sys.argv[1], sys.argv[2:]

    if mode == "help":
        _run_help(args)
    elif mode == "setup":
        _run_setup(args)
    elif mode == "generate-files":
        _run_generate_files(args)
    else:
        _run_main(args)


if __name__ == "__main__":
    main()

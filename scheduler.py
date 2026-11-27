"""Run CAMHF commands on the workstation's local clock."""

import argparse
import json
import re
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime, time as ClockTime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "scheduler" / "jobs.json"
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


@dataclass(frozen=True)
class Job:
    name: str
    at: ClockTime
    folder: Path
    command: list[str]
    days: tuple[str, ...]


def load_jobs(path: Path) -> dict[str, Job]:
    entries = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(entries, list) or not entries:
        raise ValueError("The configuration must contain a nonempty JSON array of jobs.")
    jobs = {}
    for index, entry in enumerate(entries, 1):
        if not isinstance(entry, dict):
            raise ValueError(f"Job {index} must be a JSON object.")
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip() or name in jobs:
            raise ValueError(f"Job {index} needs a unique, nonempty name.")
        at = entry.get("at")
        if not isinstance(at, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", at):
            raise ValueError(f"{name}: use HH:MM in 24-hour format for 'at'.")
        folder = entry.get("folder")
        if not isinstance(folder, str) or not folder.strip():
            raise ValueError(f"{name}: 'folder' must be a path.")
        folder = (ROOT / folder).resolve()
        if not folder.is_dir():
            raise ValueError(f"{name}: folder does not exist: {folder}")
        command = entry.get("command")
        if not isinstance(command, list) or not command or not all(isinstance(arg, str) for arg in command) or not command[0].strip():
            raise ValueError(f"{name}: 'command' must be an array with an executable and optional arguments.")
        days = entry.get("days", list(WEEKDAYS))
        if not isinstance(days, list) or not days or any(day not in WEEKDAYS for day in days):
            raise ValueError(f"{name}: 'days' must contain weekday names such as 'mon' and 'fri'.")
        jobs[name] = Job(name, ClockTime.fromisoformat(at), folder, command, tuple(days))
    return jobs


def log(message: str) -> None:
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {message}", flush=True)


def run_job(job: Job) -> int:
    executable, *arguments = job.command
    if "/" in executable or "\\" in executable:
        executable = str((job.folder / executable).resolve())
    log(f"Starting {job.name}")
    try:
        result = subprocess.run([executable, *arguments], cwd=job.folder, check=False)
    except (OSError, ValueError) as error:
        log(f"{job.name} could not start: {error}")
        return 1
    log(f"{job.name} exited with code {result.returncode}")
    return result.returncode


def watch(jobs: dict[str, Job]) -> None:
    ordered = sorted(jobs.values(), key=lambda job: job.at)
    started = datetime.now().replace(second=0, microsecond=0)
    last_runs = {}
    log(f"Watching {len(jobs)} job(s) in local time. Press Ctrl+C to stop.")
    while True:
        now = datetime.now()
        today = now.date()
        for job in ordered:
            scheduled = datetime.combine(today, job.at)
            if (
                WEEKDAYS[today.weekday()] in job.days
                and started <= scheduled <= now
                and last_runs.get(job.name) != today
            ):
                last_runs[job.name] = today
                run_job(job)
                break
        else:
            time.sleep(5)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="Path to jobs.json")
    commands = parser.add_subparsers(dest="action")
    commands.add_parser("start", help="Watch the schedule until stopped (default)")
    commands.add_parser("list", help="Show configured jobs and times")
    run = commands.add_parser("run", help="Run one job immediately and exit")
    run.add_argument("job", help="Job name from 'list'")
    args = parser.parse_args()

    try:
        jobs = load_jobs(args.config)
    except FileNotFoundError:
        parser.error(f"Config not found: {args.config}. Copy jobs.example.json to jobs.json to get started.")
    except (OSError, ValueError) as error:
        parser.error(str(error))

    try:
        if args.action == "list":
            for job in jobs.values():
                days = "daily" if set(job.days) == set(WEEKDAYS) else ", ".join(job.days)
                print(f"{job.name}: {job.at:%H:%M} ({days})")
            return 0
        if args.action == "run":
            if args.job not in jobs:
                parser.error(f"Unknown job {args.job!r}. Use 'list' to see the job names.")
            return run_job(jobs[args.job])
        watch(jobs)
    except KeyboardInterrupt:
        log("Stopped.")
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

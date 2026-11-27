"""Run CAMHF commands on the workstation's local clock."""

from __future__ import annotations

import argparse
import json
import logging
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, time as ClockTime
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "scheduler" / "jobs.json"
LOG_PATH = Path(__file__).resolve().with_name("scheduler.log")
LOGGER = logging.getLogger(__name__)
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


def configure_logging() -> None:
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S %z"
    )
    handlers = (
        logging.StreamHandler(sys.stdout),
        RotatingFileHandler(LOG_PATH, maxBytes=1024 * 1024, backupCount=3, encoding="utf-8"),
    )
    for handler in handlers:
        handler.setFormatter(formatter)
        LOGGER.addHandler(handler)
    LOGGER.setLevel(logging.INFO)


def run_job(job: Job, *, scheduled: datetime | None = None) -> int:
    trigger = f"scheduled for {scheduled:%Y-%m-%d %H:%M}" if scheduled is not None else "manual"
    started = time.monotonic()
    LOGGER.info("Started %s (%s)", job.name, trigger)
    try:
        executable, *arguments = job.command
        if "/" in executable or "\\" in executable:
            executable = str((job.folder / executable).resolve())
        result = subprocess.run([executable, *arguments], cwd=job.folder, check=False)
    except (OSError, RuntimeError, ValueError) as error:
        LOGGER.error("Failed %s (%s): could not start: %s", job.name, trigger, error)
        return 1
    except KeyboardInterrupt:
        LOGGER.warning("Interrupted %s (%s)", job.name, trigger)
        raise
    elapsed = time.monotonic() - started
    if result.returncode == 0:
        LOGGER.info("Succeeded %s (%s) in %.1fs", job.name, trigger, elapsed)
    else:
        LOGGER.error("Failed %s (%s) in %.1fs: exit code %d", job.name, trigger, elapsed, result.returncode)
    return result.returncode


def watch(jobs: dict[str, Job]) -> None:
    ordered = sorted(jobs.values(), key=lambda job: job.at)
    started = datetime.now().replace(second=0, microsecond=0)
    last_runs = {}
    LOGGER.info("Watching %d job(s) in local time. Press Ctrl+C to stop.", len(jobs))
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
                run_job(job, scheduled=scheduled)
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

    if args.action == "list":
        for job in jobs.values():
            days = "daily" if set(job.days) == set(WEEKDAYS) else ", ".join(job.days)
            print(f"{job.name}: {job.at:%H:%M} ({days})")
        return 0
    if args.action == "run" and args.job not in jobs:
        parser.error(f"Unknown job {args.job!r}. Use 'list' to see the job names.")
    try:
        configure_logging()
    except OSError as error:
        parser.exit(1, f"Could not open scheduler log {LOG_PATH}: {error}\n")

    try:
        if args.action == "run":
            return run_job(jobs[args.job])
        watch(jobs)
    except KeyboardInterrupt:
        LOGGER.info("Stopped.")
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

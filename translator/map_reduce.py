from __future__ import annotations

import argparse
import concurrent.futures
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path


SUMMARY = re.compile(
    r"Paths: (?P<checked>\d+) checked, (?P<proved>\d+) proved, "
    r"(?P<refuted>\d+) refuted, (?P<incomplete>\d+) incomplete, "
    r"(?P<stalled>\d+) stalled, (?P<inconclusive>\d+) inconclusive"
)


@dataclass(frozen=True)
class TaskResult:
    task_id: int
    status: str
    output: str


def max_step_args(max_steps: int | None) -> list[str]:
    return [] if max_steps is None else ["--max-steps", str(max_steps)]


def run_command(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=cwd, text=True, capture_output=True, check=False)


def enumerate_tasks(executable: Path, max_steps: int | None, cwd: Path) -> list[str]:
    result = run_command([str(executable), "--list-tasks", *max_step_args(max_steps)], cwd)
    if result.returncode != 0:
        message = result.stderr.strip() or result.stdout.strip() or "task planner failed"
        raise RuntimeError(message)
    return result.stdout.splitlines()


def classify(output: str, returncode: int) -> str:
    matches = SUMMARY.findall(output)
    if not matches:
        return "Inconclusive"
    checked, proved, refuted, incomplete, stalled, inconclusive = map(int, matches[-1])
    if "Setup or IF guard checks failed:" in output:
        return "Refuted"
    if refuted:
        return "Refuted"
    if incomplete:
        return "Incomplete"
    if stalled:
        return "Stalled"
    if inconclusive:
        return "Inconclusive"
    if checked == 0:
        return "Unreachable"
    if proved == checked and returncode == 0:
        return "Proved"
    return "Inconclusive"


def run_task(executable: Path, task_id: int, task_file: Path, max_steps: int | None, cwd: Path) -> TaskResult:
    result = run_command(
        [str(executable), "--replay-file", str(task_file), *max_step_args(max_steps)], cwd
    )
    output = (result.stdout + result.stderr).strip()
    return TaskResult(task_id, classify(output, result.returncode), output)


def reduce_results(results: list[TaskResult]) -> dict[str, int]:
    counts = {status: 0 for status in ("Proved", "Refuted", "Incomplete", "Stalled", "Inconclusive", "Unreachable")}
    for result in results:
        counts[result.status] += 1
    return counts


def path_summary(counts: dict[str, int], total: int) -> str:
    checked = total - counts["Unreachable"]
    inconclusive = counts["Inconclusive"] + counts["Unreachable"]
    return (
        f"{checked} checked, {counts['Proved']} proved, "
        f"{counts['Refuted']} refuted, {counts['Incomplete']} incomplete, "
        f"{counts['Stalled']} stalled, {inconclusive} inconclusive"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run generated verification paths as independent workers")
    parser.add_argument("--executable", type=Path, required=True)
    parser.add_argument("--max-steps", type=int)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--work-dir", type=Path, default=Path("build/map-reduce"))
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be a positive integer")
    if args.max_steps is not None and args.max_steps < 1:
        parser.error("--max-steps must be a positive integer")

    started = time.monotonic()
    cwd = Path.cwd()
    executable = args.executable if args.executable.is_absolute() else cwd / args.executable
    work_dir = args.work_dir if args.work_dir.is_absolute() else cwd / args.work_dir
    task_dir = work_dir / "tasks"
    task_dir.mkdir(parents=True, exist_ok=True)
    for old_task in task_dir.glob("task-*.replay"):
        old_task.unlink()

    try:
        traces = enumerate_tasks(executable, args.max_steps, cwd)
    except (OSError, RuntimeError) as error:
        print(f"MapReduce planner failed: {error}", file=sys.stderr)
        return 1

    task_files = []
    for task_id, trace in enumerate(traces, 1):
        task_file = task_dir / f"task-{task_id:04d}.replay"
        task_file.write_text(trace + ("\n" if trace else ""), encoding="utf-8")
        task_files.append((task_id, task_file))

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as executor:
        futures = [
            executor.submit(run_task, executable, task_id, task_file, args.max_steps, cwd)
            for task_id, task_file in task_files
        ]
        results = [future.result() for future in futures]

    counts = reduce_results(results)
    elapsed = time.monotonic() - started
    limit = "default" if args.max_steps is None else str(args.max_steps)
    scenarios: dict[str, list[TaskResult]] = {}
    for trace, result in zip(traces, results):
        name = trace.partition(" ")[0]
        if name.startswith("scenario:"):
            scenarios.setdefault(name.removeprefix("scenario:"), []).append(result)
    for name, scenario_results in scenarios.items():
        print(f"Scenario {name}: {path_summary(reduce_results(scenario_results), len(scenario_results))}.")
    print(
        f"Paths: {path_summary(counts, len(results))} "
        f"(step limit {limit}). Elapsed: {elapsed:.3f}s."
    )
    print(f"MapReduce: {len(results)} tasks, jobs {args.jobs}.")
    for result in results:
        if result.status != "Proved":
            print(f"Task {result.task_id:04d}: {result.status}")
            if result.output:
                print(result.output)

    return 0 if results and all(result.status == "Proved" for result in results) else 1


if __name__ == "__main__":
    sys.exit(main())

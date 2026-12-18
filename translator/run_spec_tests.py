from __future__ import annotations

import argparse
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path


SUMMARY = re.compile(
    r"Paths: (?P<checked>\d+) checked, (?P<proved>\d+) proved, "
    r"(?P<refuted>\d+) refuted, (?P<incomplete>\d+) incomplete, "
    r"(?P<stalled>\d+) stalled, (?P<inconclusive>\d+) inconclusive"
)


def run(command, cwd, capture_output=False):
    return subprocess.run(
        command,
        cwd=cwd,
        text=True,
        capture_output=capture_output,
        check=False,
    )


def cabal_command(name, cabal, cabal_args, project, builddir, component):
    return [
        *shlex.split(cabal),
        *cabal_args,
        name,
        f"--project-file={project}",
        f"--builddir={builddir}",
        component,
    ]


def summary(output):
    matches = SUMMARY.findall(output)
    return None if not matches else {key: int(value) for key, value in zip(
        ("checked", "proved", "refuted", "incomplete", "stalled", "inconclusive"),
        matches[-1],
    )}


def test_case(root, source_dir, spec, output_root, build_root, cabal, cabal_args, max_steps):
    name = spec.stem
    output_dir = output_root / name
    builddir = build_root / name
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    translate = run(
        [
            sys.executable,
            str(root / "translator" / "translate.py"),
            str(source_dir),
            str(output_dir),
            "--verify",
            str(spec),
            "--executable-package",
        ],
        root,
    )
    if translate.returncode != 0:
        print(f"Failed to translate {spec}", file=sys.stderr)
        return False

    project = output_dir / "cabal.project"
    build = run(
        cabal_command("build", cabal, cabal_args, project, builddir, "exe:m3-xv6-proof"),
        root,
    )
    if build.returncode != 0:
        print(f"Failed to build {spec}", file=sys.stderr)
        return False

    binary = run(
        cabal_command("list-bin", cabal, cabal_args, project, builddir, "exe:m3-xv6-proof"),
        root,
        capture_output=True,
    )
    if binary.returncode != 0:
        print(f"Failed to locate the verifier for {spec}", file=sys.stderr)
        return False
    binary_path = next((Path(line) for line in reversed(binary.stdout.splitlines()) if Path(line).is_file()), None)
    if binary_path is None:
        print(f"Cabal did not report a verifier for {spec}", file=sys.stderr)
        return False

    arguments = [] if max_steps is None else ["--max-steps", str(max_steps)]
    verification = run([str(binary_path), *arguments], root, capture_output=True)
    output = (verification.stdout + verification.stderr).strip()
    if output:
        print(output)
    result = summary(output)
    passed = (
        verification.returncode != 0
        and result is not None
        and result["checked"] > 0
        and result["refuted"] > 0
        and result["incomplete"] == 0
        and result["stalled"] == 0
        and result["inconclusive"] == 0
    )
    if passed:
        print(f"Passed expected refutation: {spec}")
    else:
        print(f"Expected a complete refutation: {spec}", file=sys.stderr)
    return passed


def main():
    parser = argparse.ArgumentParser(description="Run .spec files under an object's tests directory")
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("--tests-dir", type=Path)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--build-root", type=Path)
    parser.add_argument("--cabal", default=os.environ.get("CABAL", "cabal"))
    parser.add_argument("--max-steps", type=int)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    source_dir = args.source_dir.resolve()
    tests_dir = (args.tests_dir or source_dir / "tests").resolve()
    output_root = (args.output_root or root / "build" / "spec-tests" / source_dir.relative_to(root)).resolve()
    default_build_root = Path(os.environ.get("CABAL_BUILDDIR", root / "build" / "dist-newstyle"))
    if not default_build_root.is_absolute():
        default_build_root = root / default_build_root
    build_root = (args.build_root or default_build_root / "spec-tests" / source_dir.relative_to(root)).resolve()
    specs = sorted(tests_dir.glob("*.spec"))
    if not specs:
        print(f"No spec tests found in {tests_dir}")
        return 0

    default_cabal_args = (
        f'--build-summary="{root / "build" / "cabal-build-summary.log"}" '
        f'--build-log="{root / "build" / "cabal-build.log"}"'
    )
    cabal_args = shlex.split(os.environ.get("CABAL_ARGS", default_cabal_args))
    results = [
        test_case(root, source_dir, spec, output_root, build_root, args.cabal, cabal_args, args.max_steps)
        for spec in specs
    ]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())

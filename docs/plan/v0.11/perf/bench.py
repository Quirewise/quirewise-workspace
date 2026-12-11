"""Micro-benchmarks for the release toolchain (parse / text / render / raster).

Usage:
  python docs/plan/v0.11/perf/bench.py \
      --cli .tmp/build-full/quirewise-cli/quirewise.exe \
      --render .tmp/build-pdfrender/pdfrenderdump.exe \
      --raster .tmp/build-raster/pdfrasterdump.exe \
      --data docs/plan/v0.11/perf/data --runs 5
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path


def run(command: list[str]) -> float:
    started = time.perf_counter()
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)
    return time.perf_counter() - started


def median(values: list[float]) -> float:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", required=True)
    parser.add_argument("--render", required=True)
    parser.add_argument("--raster", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()
    data = Path(args.data)
    pdfs = sorted(data.glob("*.pdf"))
    if not pdfs:
        print(f"no PDF fixtures in {data}", file=sys.stderr)
        return 1

    results = []
    for pdf in pdfs:
        entry = {"pdf": pdf.name, "size": pdf.stat().st_size}
        work = data / "_work"
        work.mkdir(exist_ok=True)
        text_out = work / (pdf.stem + ".txt")
        commands = {
            "read_metadata": [args.cli, "read", str(pdf), "--metadata"],
            "read_text": [args.cli, "read", str(pdf), "--text", "-o",
                          str(text_out), "--overwrite"],
            "render_list": [args.render, str(pdf)],
            "raster_page": [args.raster, str(pdf)],
        }
        for name, command in commands.items():
            timings = []
            for _ in range(args.runs):
                try:
                    timings.append(run(command))
                except subprocess.CalledProcessError:
                    timings = []
                    break
            if timings:
                entry[name] = round(median(timings) * 1000.0, 2)
        results.append(entry)
        print(json.dumps(entry))

    report = {"runs": args.runs, "results": results}
    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2) + "\n",
                                  encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

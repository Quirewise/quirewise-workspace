"""Generates the benchmark corpus (a text file; convert it with the CLI).

Usage:
  python docs/plan/v0.11/perf/make_data.py --cli .tmp/build-full/quirewise-cli/quirewise.exe \
      --out .tmp/perf-data
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", required=True)
    parser.add_argument("--out", default=".tmp/perf-data")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    lines = [f"Paragraph {i:04d}: the quick brown fox jumps over the lazy dog. " * 3
             for i in range(1200)]
    text = out / "big.txt"
    text.write_text("\n\n".join(lines), encoding="utf-8")
    subprocess.run([args.cli, "convert", str(text), "--to", "pdf", "-o",
                    str(out / "big.pdf"), "--overwrite"], check=True)
    print(f"corpus in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

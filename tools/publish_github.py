#!/usr/bin/env python3
"""Create the Quirewise GitHub repositories and push the private tree.

SAFETY: this script is dry-run by default. It will not create repositories or
push anything unless BOTH are true:

  * --execute is passed
  * QUIREWISE_UPLOAD_APPROVED=1 is set in the environment

The project owner must approve the exact repository list before that command is
run. The script never changes repository visibility; everything is created
private.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REPOS = [
    ("quirewise-core", ROOT / "libraries/quirewise-core", "Core IR, provider contract, verbs and containers"),
    ("quirewise-base", ROOT / "libraries/quirewise-base", "Runtime, compression, crypto, charset and page contract"),
    ("quirewise-txt", ROOT / "libraries/quirewise-txt", "TXT, HTML, Markdown and markup text providers"),
    ("quirewise-pdf", ROOT / "libraries/quirewise-pdf", "PDF reader, writer, encryption and repair"),
    ("quirewise-office", ROOT / "libraries/quirewise-office", "DOCX/ODT/PPTX/ODP/XLSX/ODS, XLS/CSV/TSV and EML/HWPX"),
    ("quirewise-ebook", ROOT / "libraries/quirewise-ebook", "EPUB/FB2/MOBI/AZW3 and ebook extras"),
    ("quirewise-image", ROOT / "libraries/quirewise-image", "Image codecs and provider"),
    ("quirewise-page", ROOT / "libraries/quirewise-page", "DjVu/UVZ/CAJ/CEB containers and comics"),
    ("quirewise-pdg", ROOT / "libraries/quirewise-pdg", "PDG/PDZ provider (PRIVATE; depends only on page)"),
    ("quirewise-archive", ROOT / "libraries/quirewise-archive", "ZIP/TAR/7z/RAR archive provider"),
    ("quirewise-data", ROOT / "libraries/quirewise-data", "JSON/YAML/TOML/XML structured data provider"),
    ("quirewise-vector", ROOT / "libraries/quirewise-vector", "SVG/DXF/DWG vector provider"),
    ("quirewise-media", ROOT / "libraries/quirewise-media", "Audio metadata and subtitle providers"),
    ("quirewise-xps", ROOT / "libraries/quirewise-xps", "XPS FixedPage provider"),
    ("quirewise-cli", ROOT / "libraries/quirewise-cli", "Quirewise CLI"),
    ("quirewise-conformance", ROOT / "libraries/quirewise-conformance", "Conformance corpus and runner (private)"),
    ("quirewise-dist", ROOT.parent / "Quirewise-dist", "Release build and packaging repository"),
    ("quirewise-workspace", ROOT, "Workspace docs, tools, publication policy and CI"),
]


def run(command: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    print("+", " ".join(str(part) for part in command))
    return subprocess.run(command, cwd=cwd, text=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--owner", required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--only", action="append", default=[])
    args = parser.parse_args()

    selected = [item for item in REPOS if not args.only or item[0] in args.only]
    print(f"owner: {args.owner}")
    print(f"repositories: {len(selected)} (all private)")
    for name, path, description in selected:
        branch = subprocess.check_output(
            ["git", "-C", str(path), "branch", "--show-current"], text=True
        ).strip()
        dirty = subprocess.check_output(
            ["git", "-C", str(path), "status", "--porcelain"], text=True
        ).strip()
        print(f"  {name:24} {branch:6} {'DIRTY' if dirty else 'clean':6} {path}")
        if description:
            print(f"    {description}")

    if not args.execute:
        print("\ndry-run only; pass --execute and QUIREWISE_UPLOAD_APPROVED=1 to upload")
        return 0
    if os.environ.get("QUIREWISE_UPLOAD_APPROVED") != "1":
        print("refusing to upload: QUIREWISE_UPLOAD_APPROVED=1 is not set", file=sys.stderr)
        return 2

    gh = os.environ.get("GH_EXE", "gh")
    if run([gh, "auth", "status"]).returncode != 0:
        print("gh is not authenticated", file=sys.stderr)
        return 2

    for name, path, description in selected:
        branch = subprocess.check_output(
            ["git", "-C", str(path), "branch", "--show-current"], text=True
        ).strip()
        if branch != "main":
            print(f"refusing {name}: branch is {branch}, expected main", file=sys.stderr)
            return 2
        view = subprocess.run(
            [gh, "repo", "view", f"{args.owner}/{name}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if view.returncode == 0:
            print(f"refusing {name}: repository already exists", file=sys.stderr)
            return 2
        created = run(
            [gh, "repo", "create", f"{args.owner}/{name}", "--private", "--description", description]
        )
        if created.returncode != 0:
            return created.returncode
        run(["git", "-C", str(path), "remote", "remove", "origin"], cwd=None)
        run(["git", "-C", str(path), "remote", "add", "origin",
             f"https://github.com/{args.owner}/{name}.git"])
        pushed = run(["git", "-C", str(path), "push", "-u", "origin", "main"])
        if pushed.returncode != 0:
            return pushed.returncode
    print("upload complete; all repositories are private")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

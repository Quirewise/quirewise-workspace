#!/usr/bin/env python3
"""Absorb restored v0.3 sources into v0.5 packages.

The tool never edits ``legacy/v0.3``. It copies selected libraries, rewrites
identifiers and include paths at the *source* level, and writes a report. It
replaces the old objcopy/prefix_legacy approach: symbol names are changed in
C, not in static archives.

Usage:
    python tools/absorb_v03.py --dry-run
    python tools/absorb_v03.py --library base --apply
    python tools/absorb_v03.py --matrix document
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEGACY = ROOT / "legacy" / "v0.3" / "libraries"
LIBRARIES = ROOT / "libraries"


@dataclass(frozen=True)
class Target:
    package: str
    token: str            # used for macros/types: BASE, DATA, PAGE, ...
    slug: str             # used for functions/paths: base, data, page, ...
    libs: tuple[str, ...]  # v0.3 library directory names


TARGETS: dict[str, Target] = {
    "base": Target("quirewise-base", "BASE", "base",
                   ("quirewise-runtime", "quirewise-compression",
                    "quirewise-crypto", "quirewise-charset")),
    "data": Target("quirewise-data", "DATA", "data", ("quirewise-data",)),
    "archive": Target("quirewise-archive", "ARCHIVE", "archive",
                      ("quirewise-archive",)),
    "image": Target("quirewise-image", "IMAGE", "image", ("quirewise-image",)),
    "page": Target("quirewise-page", "PAGE", "page",
                   ("quirewise-page", "quirewise-pdg", "quirewise-comic")),
    "vector": Target("quirewise-vector", "VECTOR", "vector",
                     ("quirewise-vector",)),
    "office": Target("quirewise-office", "OFFICE", "office",
                     ("quirewise-spreadsheet",)),
    "txt": Target("quirewise-txt", "TXT", "txt", ("quirewise-text",)),
    "ebook": Target("quirewise-ebook", "EBOOK", "ebook", ("quirewise-ebook",)),
    "media": Target("quirewise-media", "MEDIA", "media",
                    ("quirewise-audio", "quirewise-subtitle")),
}

# Old public header -> (owning target key, new basename relative to that
# package's include/quirewise/<slug>/).
HEADER_OWNER: dict[str, tuple[str, str]] = {
    "runtime.h": ("base", "runtime.h"),
    "status.h": ("base", "status.h"),
    "document.h": ("base", "page_contract.h"),
    "format.h": ("base", "format.h"),
    "compression.h": ("base", "compression.h"),
    "crypto.h": ("base", "crypto.h"),
    "charset.h": ("base", "charset.h"),
    "data.h": ("data", "internal/data.h"),
    "docbook.h": ("data", "internal/docbook.h"),
    "opml.h": ("data", "internal/opml.h"),
    "xml.h": ("data", "internal/xml.h"),
    "archive.h": ("archive", "internal/archive.h"),
    "rar.h": ("archive", "internal/rar.h"),
    "seven_zip.h": ("archive", "internal/seven_zip.h"),
    "image.h": ("image", "internal/image.h"),
    "image_folder.h": ("image", "internal/image_folder.h"),
    "image_processing.h": ("image", "internal/image_processing.h"),
    "page_status.h": ("page", "internal/page_status.h"),
    "caj.h": ("page", "internal/caj.h"),
    "ceb.h": ("page", "internal/ceb.h"),
    "djvu.h": ("page", "internal/djvu.h"),
    "uvz_parser.h": ("page", "internal/uvz_parser.h"),
    "pdg.h": ("page", "internal/pdg.h"),
    "pdz.h": ("page", "internal/pdz.h"),
    "pdz_pdf.h": ("page", "internal/pdz_pdf.h"),
    "comic.h": ("page", "internal/comic.h"),
    "pdg.h": ("page", "internal/pdg.h"),
    "pdz.h": ("page", "internal/pdz.h"),
    "comic.h": ("page", "internal/comic.h"),
    "vector.h": ("vector", "internal/vector.h"),
    "cad.h": ("vector", "internal/cad.h"),
    "svg.h": ("vector", "internal/svg.h"),
    "svgz.h": ("vector", "internal/svgz.h"),
    "spreadsheet.h": ("office", "internal/spreadsheet.h"),
    "text.h": ("txt", "internal/text.h"),
    "asciidoc.h": ("txt", "internal/asciidoc.h"),
    "html_grid.h": ("txt", "internal/html_grid.h"),
    "latex.h": ("txt", "internal/latex.h"),
    "man.h": ("txt", "internal/man.h"),
    "markdown.h": ("txt", "internal/markdown.h"),
    "mediawiki.h": ("txt", "internal/mediawiki.h"),
    "org.h": ("txt", "internal/org.h"),
    "plain_text.h": ("txt", "internal/plain_text.h"),
    "rst.h": ("txt", "internal/rst.h"),
    "rtf.h": ("txt", "internal/rtf.h"),
    "textile.h": ("txt", "internal/textile.h"),
    "typst.h": ("txt", "internal/typst.h"),
    "ebook.h": ("ebook", "internal/ebook.h"),
    "htmlz.h": ("ebook", "internal/htmlz.h"),
    "mdx.h": ("ebook", "internal/mdx.h"),
    "mdd.h": ("ebook", "internal/mdd.h"),
    "pml.h": ("ebook", "internal/pml.h"),
    "text_archive.h": ("ebook", "internal/text_archive.h"),
    "audio.h": ("media", "internal/audio.h"),
    "encrypted_music.h": ("media", "internal/encrypted_music.h"),
    "subtitle.h": ("media", "internal/subtitle.h"),
}

# Shared v0.3 runtime types that collide with v0.5 core types.
TYPE_MAP = {
    "QwStatus": "QwBaseStatus",
    "QwFormatId": "QwBaseFormatId",
    "QwDocument": "QwBaseDocument",
    "QwDocumentKind": "QwBaseDocumentKind",
    "QwPageImage": "QwBasePageImage",
    "QwPageImageKind": "QwBasePageImageKind",
    "QwPageAcquireFn": "QwBasePageAcquireFn",
    "QwPageReleaseFn": "QwBasePageReleaseFn",
    "QwDocumentDisposeFn": "QwBaseDocumentDisposeFn",
    "QwRuntimeStatus": "QwBaseRuntimeStatus",
    "QwRuntimeBuffer": "QwBaseRuntimeBuffer",
    "QwCompression7zCoder": "QwBaseCompression7zCoder",
    "QwCompressionInflateStatus": "QwBaseCompressionInflateStatus",
    "QwCryptoStatus": "QwBaseCryptoStatus",
    "QwCryptoPdgDeslikeSchedule": "QwBaseCryptoPdgDeslikeSchedule",
    "QwCharsetStatus": "QwBaseCharsetStatus",
}

IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
INCLUDE_RE = re.compile(r'^(\s*#\s*include\s*[<"])([^">]+)([">])')

# Cross-package calls always route to the owning target namespace, even when
# the caller is a different v0.3 library.
FOREIGN_PREFIXES = {
    "qw_runtime_": "qwbase_runtime_",
    "qw_compression_": "qwbase_compression_",
    "qw_crypto_": "qwbase_crypto_",
    "qw_charset_": "qwbase_charset_",
    "qw_data_": "qwdata_",
    "qw_xml_": "qwdata_generic_xml_",
    "qw_image_": "qwimage_",
    "qw_plain_text_": "qwtxt_plain_text_",
    "qw_jpeg_": "qwimage_jpeg_",
    "qw_png_": "qwimage_png_",
    "qw_tiff_": "qwimage_tiff_",
    "qw_bmp_": "qwimage_bmp_",
    "qw_zip_": "qwarchive_zip_",
    "qw_rar_": "qwarchive_rar_",
    "qw_tar_": "qwarchive_tar_",
    "qw_seven_zip_": "qwarchive_seven_zip_",
    "qw_archive_": "qwarchive_",
}
FOREIGN_MACROS = {
    "QW_RUNTIME_": "QWBASE_RUNTIME_",
    "QW_COMPRESSION_": "QWBASE_COMPRESSION_",
    "QW_CRYPTO_": "QWBASE_CRYPTO_",
    "QW_CHARSET_": "QWBASE_CHARSET_",
    "QW_IMAGE_": "QWIMAGE_",
    "QW_ARCHIVE_": "QWARCHIVE_",
    "QW_PAGE_IMAGE_": "QW_PAGE_IMAGE_",
    "QW_DOCUMENT_": "QW_DOCUMENT_",
    "QW_FORMAT_": "QW_FORMAT_",
}


def target_for_lib(lib_dir: str) -> Target | None:
    for target in TARGETS.values():
        if lib_dir in target.libs:
            return target
    return None


def header_target(path: str) -> str | None:
    base = Path(path).name
    owner = HEADER_OWNER.get(base)
    if owner is None:
        return None
    key, rel = owner
    return f"quirewise/{TARGETS[key].slug}/{rel}"


def _map_identifier(name: str, target: Target) -> str:
    if name in TYPE_MAP:
        return TYPE_MAP[name]
    for old, new in FOREIGN_PREFIXES.items():
        if name.startswith(old):
            return new + name[len(old):]
    for old, new in FOREIGN_MACROS.items():
        if name.startswith(old):
            return new + name[len(old):]
    if target.slug == "page":
        if name.startswith("pdg_"):
            return "qwpage_pdg_" + name[4:]
        if name.startswith("pdz_"):
            return "qwpage_pdz_" + name[4:]
    # qw_<lib>_* -> qw<slug>_*; merged packages keep the source segment so
    # same-named helpers from different donor libraries cannot collide.
    for lib in target.libs:
        suffix = lib.removeprefix("quirewise-").replace("-", "_")
        prefix = f"qw_{suffix}_"
        if name.startswith(prefix):
            keep = suffix if (len(target.libs) > 1 and suffix != target.slug) else ""
            middle = f"{keep}_" if keep else ""
            return "qw" + target.slug + "_" + middle + name[len(prefix):]
    if name.startswith("qw_"):
        if target.slug == "data":
            return "qwdata_generic_" + name[3:]
        return "qw" + target.slug + "_" + name[3:]
    if target.slug == "media":
        if name.startswith("QwAudio"):
            return "QwMediaAudio" + name[len("QwAudio"):]
        if name.startswith("QwSubtitle"):
            return "QwMediaSubtitle" + name[len("QwSubtitle"):]
    # Qw<Lib>... -> Qw<Token>...
    for lib in target.libs:
        camel = "".join(part.title() for part in lib.removeprefix("quirewise-").split("-"))
        if name.startswith("Qw" + camel):
            return "Qw" + target.token.title() + name[len("Qw" + camel):]
    # QW_<LIB>_* -> QW<TARGET>_*
    for lib in target.libs:
        upper = lib.removeprefix("quirewise-").replace("-", "_").upper()
        prefix = f"QW_{upper}_"
        if name.startswith(prefix):
            keep = upper if (len(target.libs) > 1 and upper.lower() != target.slug) else ""
            middle = f"{keep}_" if keep else ""
            return "QW" + target.token + "_" + middle + name[len(prefix):]
    if name.startswith("QUIREWISE_"):
        return name.replace("QUIREWISE_", f"QUIREWISE_{target.token}_", 1)
    return name


def rewrite(text: str, target: Target) -> tuple[str, int]:
    text = text.lstrip("\ufeff")
    lines = text.splitlines(keepends=True)
    changed = 0
    out: list[str] = []
    for line in lines:
        match = INCLUDE_RE.match(line)
        if match:
            new_header = header_target(match.group(2))
            if new_header is not None:
                out.append(f'{match.group(1)}{new_header}{match.group(3)}{line[match.end():]}')
                changed += 1
                continue
        out.append(_rewrite_line(line, target))
    return "".join(out), changed


def _rewrite_line(line: str, target: Target) -> str:
    result: list[str] = []
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if ch == "/" and i + 1 < n and line[i + 1] == "/":
            result.append(line[i:])
            break
        if ch == "/" and i + 1 < n and line[i + 1] == "*":
            end = line.find("*/", i + 2)
            if end == -1:
                result.append(line[i:])
                break
            result.append(line[i:end + 2])
            i = end + 2
            continue
        if ch in ('"', "'"):
            quote = ch
            j = i + 1
            while j < n:
                if line[j] == "\\":
                    j += 2
                    continue
                if line[j] == quote:
                    j += 1
                    break
                j += 1
            result.append(line[i:j])
            i = j
            continue
        if ch.isascii() and (ch.isalpha() or ch == "_"):
            match = IDENT_RE.match(line, i)
            assert match is not None
            result.append(_map_identifier(match.group(0), target))
            i = match.end()
            continue
        result.append(ch)
        i += 1
    return "".join(result)


def iter_sources(target: Target):
    for lib in target.libs:
        lib_dir = LEGACY / lib
        if not lib_dir.is_dir():
            continue
        for root_name in ("include", "src"):
            root = lib_dir / root_name
            if not root.is_dir():
                continue
            for path in sorted(root.rglob("*")):
                if path.is_file() and path.suffix in {".c", ".h"}:
                    yield lib, path


def destination(target: Target, source: Path) -> Path:
    package = LIBRARIES / target.package
    if source.suffix == ".h" and "include" in source.parts:
        owner = header_target(str(source))
        if owner is not None:
            return package / "include" / owner
    lib = next(l for l in target.libs if source.is_relative_to(LEGACY / l))
    rel = source.relative_to(LEGACY / lib)
    return package / "src" / "v03" / lib.removeprefix("quirewise-") / rel


def report(dry_run: bool) -> dict:
    entries = []
    for key, target in TARGETS.items():
        package = LIBRARIES / target.package
        if not package.exists():
            entries.append({"target": key, "package": target.package,
                            "status": "missing-package"})
            continue
        for lib, path in iter_sources(target):
            text = path.read_text(encoding="utf-8", errors="replace")
            rewritten, include_changes = rewrite(text, target)
            entries.append({
                "target": key,
                "package": target.package,
                "source": str(path.relative_to(ROOT)).replace("\\", "/"),
                "destination": str(destination(target, path).relative_to(ROOT)).replace("\\", "/"),
                "include_changes": include_changes,
                "changed": rewritten != text,
            })
    return {"entries": entries,
            "counts": {
                "files": len(entries),
                "targets": len(TARGETS),
                "missing_packages": sum(1 for e in entries if e.get("status")),
            }}


def iter_tests(target: Target):
    for lib in target.libs:
        tests = LEGACY / lib / "tests"
        if not tests.is_dir():
            continue
        for path in sorted(tests.glob("*.c")):
            yield lib, path


def test_destination(target: Target, source: Path) -> Path:
    return LIBRARIES / target.package / "tests" / source.name


def apply_target(key: str) -> int:
    target = TARGETS[key]
    package = LIBRARIES / target.package
    if not package.exists():
        print(f"missing target package: {package}")
        return 1
    written = 0
    for _, source in iter_sources(target):
        text = source.read_text(encoding="utf-8", errors="replace")
        rewritten, _ = rewrite(text, target)
        dest = destination(target, source)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(rewritten, encoding="utf-8")
        written += 1
    for _, source in iter_tests(target):
        text = source.read_text(encoding="utf-8", errors="replace")
        rewritten, _ = rewrite(text, target)
        dest = test_destination(target, source)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(rewritten, encoding="utf-8")
        written += 1
    print(f"absorbed {written} files into {package}")
    return 0


def document_matrix() -> int:
    root = LEGACY / "quirewise-document"
    rows = []
    for path in sorted(root.rglob("*")):
        if path.suffix not in {".c", ".h"}:
            continue
        rel = str(path.relative_to(root)).replace("\\", "/")
        if "pdf" in rel:
            target = "quirewise-pdf"
        elif "email" in rel or "hwpx" in rel or "office" in rel:
            target = "quirewise-office"
        elif "png" in rel:
            target = "quirewise-image"
        else:
            target = "drop"
        rows.append({"source": rel, "target": target})
    print(json.dumps(rows, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--library", choices=sorted(TARGETS))
    parser.add_argument("--matrix", choices=["document"])
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args()

    if args.matrix:
        return document_matrix()
    if args.apply:
        if not args.library:
            parser.error("--apply requires --library")
        return apply_target(args.library)

    result = report(dry_run=True)
    text = json.dumps(result, indent=2)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text + "\n", encoding="utf-8")
    print(json.dumps(result["counts"], indent=2))
    for entry in result["entries"][:20]:
        if "source" not in entry:
            print(f'{entry["target"]:8} MISSING {entry["package"]}')
            continue
        print(f'{entry["target"]:8} {entry["source"]} -> {entry["destination"]}')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

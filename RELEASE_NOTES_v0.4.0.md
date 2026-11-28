# v0.4.0 release notes

> Release date: 2026-11-23
> License: MIT · Language: C11 · Runtime dependencies: none

## Highlights

- **Contract-first rewrite**: multi-view Document IR v1 (Flow / Fixed /
  Presentation / Sheet) with deterministic canonical JSON.
- **Three public verbs**: `read`, `write`, `convert`; repair is a read mode
  (`R1`/`R2`/`R3`), validation is the external conformance package.
- **14 T1 read formats**, **8 T1 write targets**, 112-pair conversion matrix with
  declared content loss.
- **Repair matrix**: R1/R2 for all 14 T1 formats, R3 for PDF and EPUB, explicit
  rejection of unrepairable inputs.
- **Zero runtime dependencies**: ZIP, DEFLATE, XML, JSON, SHA-256 and all readers
  and writers are implemented in-tree.
- **Quality gates G0–G7** complete with archived evidence.

## Formats

Read: TXT, HTML, Markdown, PDF, DOCX, ODT, PPTX, ODP, XLSX, ODS, EPUB, FB2,
MOBI, AZW3.

Write targets: TXT, HTML, Markdown, DOCX, PDF, EPUB, MOBI, AZW3.

Known declared limitations (reported as losses/warnings, never silent):

- PDF writer: images are placeholders, layout is reflowed from the Fixed view.
- MOBI/AZW3 writer: images are not embedded (alt text only).
- TXT: text only; footnote structure is dropped by several writers.
- R3 is only declared for PDF (orphan page tree rebuild) and EPUB (spine rebuild
  from chapter parts).

## Evidence

| Gate | Result |
|---|---|
| conformance (committed corpus) | 79/79 cases, 2,325 checks |
| full corpus (G6) | 10,065 entries, 10,075 cases, 302,205 checks, 100% |
| private holdout | 199/199 cases, 100% (aggregate only) |
| ASan/UBSan/LSan unit tests | 19/19 |
| ASan mutation fuzz | 1,000 iterations, 0 failures |
| read benchmark | p95 32 ms, peak RSS 6.1 MB |
| external PDF oracle | pypdf 6.16.2 + mutool 1.23.0, 100% |

## Post-release cleanup

After the v0.4.0 release the v0.3 tree (`app/`, `external-consumer-template/`
and the 17 legacy libraries) was removed from the workspace at the maintainer's
request. The workspace is v0.4-only; archived v0.3 tags are the only rollback
source.

## Upgrade

v0.4 is a destructive migration: no shims, no dual-track headers, no v0.3 API
compatibility. See `docs/plan/v0.4/MIGRATION_v0.4.md`.

## Checksums and tags

Each package repository and the root docs repository are tagged `v0.4.0`.
Source archives can be generated with `git archive v0.4.0`. Package versions are
declared in each CMake project (`project(... VERSION 0.4.0)`).

## Security

See `SECURITY.md`. Untrusted input is sandboxed in-process by byte, memory,
inflation-ratio, page, block, depth and time budgets; no network access is
performed.

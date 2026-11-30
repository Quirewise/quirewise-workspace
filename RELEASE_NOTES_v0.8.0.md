# Quirewise 0.8.0 release notes

> Release date: 2026-11-30
> License: MIT · Language: C11 · Runtime dependencies: none
> Build: Zig 0.16 (`zig cc`) for release artifacts

## Highlights

- **Zig-based release pipeline.** The native CLI is cross-compiled with
  `zig cc`; no host cross-toolchain is required. Published CLI targets:
  Linux x86_64/aarch64/armv7/riscv64 (musl), Windows x86_64/aarch64 (MinGW),
  and macOS x86_64.
- **Full flavor 55 providers / 111 format ids / 35 write targets** for
  Windows x64, including the private PDG/PDZ provider.
- **PDF scope**: object-level merge/split, PDF/A-1b/2b/3b, CCITT G3/G4, and
  JBIG2 (generic-region write; symbol/text/refinement/Huffman/halftone read).
- **Quality fixes**: native CLI smoke checks follow the provider capability
  matrix; HWPX section-style buffer is initialized (macOS invalid-UTF-8 bug);
  conformance fixtures are stored byte-exactly across platforms; CI schema path
  and full-public gate corrected.

## Artifacts

| Platform | Contents |
|---|---|
| `linux-x64`, `linux-arm64`, `linux-armv7`, `linux-riscv64` | native CLI zip |
| `win-x64`, `win-arm64` | native CLI zip |
| `macos-x64` | native CLI zip |
| `win-x64` (host) | native + full: CLI, C SDK, Python wheel, Zig package |

The cross-compiled zips are CLI-only. C SDK, Python wheel and Zig package are
produced for Windows x64 (native and full) with `verify_release.py` passing.

## Verification

```text
full CTest          101/101
native CTest         53/53
full-public CTest    93/93 (54 providers, no PDG)
conformance         109/109 cases, 5,047 checks
public conformance  105/105 cases (pdg/pdz excluded)
release verify      native and full win-x64 passed
```

## Known limitations

- Cross artifacts are CLI-only; language packages are Windows x64.
- The full flavor needs the private `quirewise-pdg` package; the public CI
  matrix builds the native flavor.
- macOS arm64 is not built by the current runner matrix.
- JBIG2 code-table/custom-Huffman/MMR-halftone streams, merge/split outlines and
  tagged structure remain future work.

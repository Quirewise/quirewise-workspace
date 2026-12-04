# Quirewise 0.9.0 release notes

> Release date: 2026-12-04
> License: MIT · Language: C11 · Runtime dependencies: none
> Build: Zig 0.16 (`zig cc`) for release artifacts

## Highlights

- **In-tree AVIF, HEIC and JPEG XL decoders.** No bundled third-party code:
  AV1 intra (AVIF, 8-bit), HEVC intra (HEIC, 8-bit) and JPEG XL lossless
  modular are decoded by new C11 modules in `quirewise-image`. Verified
  samples match ffmpeg/aomdec/libde265 byte for byte, RGB included.
- **Reachable from the product surface.** The image provider now registers
  `avif`, `heic` and `jxl` format ids, the `.avif/.heic/.heif/.hif/.jxl`
  extensions and the ISO BMFF `ftyp` / JXL `FF 0A` magic rules.
  `quirewise read` and `convert` work without `--format`; IR `source.format`
  reports the detected id. The full flavor is now **63 providers /
  157 format ids / 43 write targets**; the image provider reads 62 formats
  and writes 20.
- **Regression corpus.** Two new 64x48 AVIF fixtures (libaom 4:4:4, rav1e
  4:2:0) with ffmpeg references, a reproducible generator
  (`tools/make_codec_fixtures.py`), a provider-surface test, and three
  conformance cases (`avif-plain-01`, `heic-intra-01`, `jxl-lossless-01`).
- **Docs and release alignment.** README/CI/dist numbers were reconciled with
  the actual provider matrix, and the v0.9 plan records the remaining codec
  boundaries instead of implying full coverage.

## Quality

| Item | Result |
|---|---|
| image package CTest | **40/40** |
| native workspace CTest | **70/70** |
| full workspace CTest | **115/115** |
| conformance | **323/324 cases, 16,238 checks** (the single failure is the `oracles` case, which needs Python's `expat` module in the local Python build) |
| CLI end-to-end | full-flavor AVIF/HEIC/JXL `convert --to png` byte-exact against ffmpeg on the verified samples |
| provider surface | magic detection, extension mapping, registry ownership, labelled read and magic-only convert all covered by `image_provider_surface_test` |
| release verification | `verify_release.py` green for the native and full Windows x64 payloads |

## Known limits

- **AVIF** is 8-bit only; 10/12-bit streams are rejected. Some 4:2:0
  bitstreams (notably ffmpeg/libaom's default `yuv420p` still-picture output
  and SVT-AV1 at 64x48) currently decode to black instead of failing; the
  exact reproducer is recorded in
  [docs/plan/v0.9/V0.9_PLAN.md](docs/plan/v0.9/V0.9_PLAN.md#4-已知边界必须在文档中保留).
  4:4:4 and identity paths are covered by the corpus.
- **JPEG XL** covers lossless modular streams of the shape used by the
  fixtures; general libjxl output and VarDCT are not implemented yet.
- **HEIC** is the 8-bit intra path (HEVC Main); Main10 is not verified.
- The test corpus stays synthetic: third-party sample images were not imported
  because their licences could not meet the repository's no-third-party-assets
  policy (see `tests/data/PROVENANCE.md`).

## Artifacts

`quirewise-dist/dist/0.9.0/win-x64/` contains the CLI, C SDK, Python wheel and
Zig package; `full/` is the 63-provider payload (62 without the private PDG
package) and is the payload that includes the image provider and the new
codecs. The GitHub release carries Zig-compiled **native** CLI zips for
`linux-x64`, `linux-arm64`, `linux-armv7`, `linux-riscv64`, `win-x64`,
`win-arm64` and `macos-x64`; native flavor does not link the image provider,
so AVIF/HEIC/JXL are available in the full Windows x64 payload.

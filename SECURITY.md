# Security policy

## Supported versions

| Version | Supported |
|---|---|
| v0.4.x | ✅ |
| v0.3.x | removed from this workspace; archived tags only |
| older | ❌ |

## Reporting a vulnerability

Do **not** open a public issue for a suspected vulnerability. Use the private
security advisory of the hosting forge, or contact the maintainers through the
private channel listed in the repository profile. Include:

- affected version/commit and platform;
- a minimal reproducer (input file, command line, expected/actual behaviour);
- whether the issue requires repair mode or a specific limit configuration;
- sanitizer output if available.

Please avoid attaching real personal documents; minimize or synthesize input.

## Threat model

Quirewise processes untrusted documents. The v0.4 runtime:

- performs **no network access** and starts no subprocesses;
- does not execute macros, scripts, JavaScript or embedded binaries;
- enforces byte, page, block, depth, memory and inflate-ratio budgets
  (`QwLimits`; CLI `--limits`);
- verifies ZIP CRC-32, bounds record tables, and never trusts declared lengths
  without bound checks;
- returns a classified error (`FORMAT`, `RESOURCE`, `SECURITY`, …) instead of
  aborting on malformed input.

External oracles (pypdf, mutool, epubcheck, calibre, pandoc, LibreOffice) are
development/CI only, pinned and offline. They are never invoked by the released
runtime; conformance runs them with a timeout and treats their output as data.

## Out of scope

- denial of service caused by intentionally exceeding configured limits when the
  caller disables them;
- parser differences in third-party oracles;
- documents protected by DRM/encryption (explicitly rejected);
- the removed v0.3 tree; it is not present or supported in this workspace.

## Release integrity

Every release is tagged `v0.4.x` in each package repository; the SBOM and
license inventory are archived under `docs/reports/`. Reproduce builds with the
commands in the root README; development dependencies are optional and pinned.

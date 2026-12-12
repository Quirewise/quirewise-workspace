# 发布验收（0.9.0 / 0.10.0，2026-12-11）

本文件记录 100+ 轮开发后的完整发布闸门：产物构建、校验、清单与已知限制。

## 1. 产物矩阵

| 平台 | 产物 | 构建来源 |
|---|---|---|
| win-x64（native） | CLI、C SDK、Python wheel、Zig 包 | 本地 `build_release.py --flavor native`（含 CTest） |
| win-x64（full） | 同上 + 63 providers | 本地 `build_release.py --flavor full`（含 CTest） |
| linux-x64 | CLI、C SDK、wheel、Zig 包 | CI `release-build`（Zig 交叉编译） |
| macos-arm64 | CLI、C SDK、wheel、Zig 包 | CI `release-build`（原生编译） |

## 2. 本地校验

```text
python tools/build_release.py --workspace F:\Code\06_Toolbox\Quirewise --flavor native
python tools/verify_release.py --artifacts dist/0.9.0/win-x64
  → verification passed

python tools/build_release.py --workspace F:\Code\06_Toolbox\Quirewise --flavor full
python tools/verify_release.py --artifacts dist/0.9.0/win-x64/full
  → verification passed
```

`verify_release` 覆盖：CLI 版本/转换/读回、C SDK 消费端（含 raster）、
Python wheel（raster/thumbnail/status_action）、Zig `build test`。

## 3. 清单与校验和

- `manifest.json`：version 0.9.0；native 8 条、full 4 条 artifact 记录；
- `sbom.cdx.json`：native 19、full 27 个组件；
- `SHA256SUMS`：native 与 full 各自覆盖**本 flavor**的文件（已修复此前 native
  校验和包含 `full/` 子目录、导致重建 full 后 native sums 失效的问题）；
- 重新校验：native `ok=True`、full `ok=True`。

## 4. CI 三平台

运行 `48811202304`（`flavor=both`）：

```
windows  completed success
linux    completed success
macos    completed success
```

每个 job 完成：workspace 克隆 → 构建 → CLI 冒烟 → `verify_release` → 产物上传。

## 5. 已知限制（随发布）

| 项 | 状态 |
|---|---|
| JPX 4 通道 CMYK | 未支持（`qwjp2_probe` 异常待查，已记录） |
| 平台矩阵 | win-x64 / linux-x64 / macos-arm64；无 iOS/Android/linux-arm64 |
| 文本层 | 轴对齐包络 + 四角；回退路径 `code=0`；无 RTL 复杂排版 |
| ICC | mAB/mBA 的矩阵与 3 输入矩阵路径未实现（CMYK 场景不适用） |

## 6. 验收结论

**通过（带上述已知限制）**。三平台产物可构建、可校验、清单/SBOM/校验和一致；
Windows native/full 经完整 `verify_release` 通过。

## 7. 复现命令

```bash
# Windows（本地，分两次 flavor）
python tools/build_release.py --workspace ../Quirewise --flavor native
python tools/verify_release.py --artifacts dist/0.9.0/win-x64
python tools/build_release.py --workspace ../Quirewise --flavor full
python tools/verify_release.py --artifacts dist/0.9.0/win-x64/full

# 三平台（CI）
gh workflow run release.yml -R Quirewise/quirewise-dist -f flavor=both
```

## 8. 0.10.0 版本推进（2026-12-11）

- `VERSION` 0.9.0 → 0.10.0；产物、wheel、manifest 全部同步；
- 修复两处随版本推进暴露的问题：
  1. `cli_smoke.py` 硬编码 `0.9.0` → 改为接受任意语义版本；
  2. wheel 版本来自 `pyproject.toml` 而非 `VERSION` → 构建时从 `VERSION` 重写；
- 打包前清理该 flavor 输出目录，避免旧版本 wheel/zip 残留；
- Windows native/full 重新构建并 `verify_release` 通过；SHA256SUMS 校验 `ok=True`。

## 9. 0.10.0 三平台 CI 验收（2026-12-11）

运行 `48816287231`（`flavor=both`）：

```
windows  completed success
linux    completed success
macos    completed success
```

产物命名核对（来自 job 日志）：

| 平台 | 产物（节选） |
|---|---|
| win-x64 | `cli/quirewise-0.10.0-win-x64.zip`、`python/quirewise-0.10.0-py3-none-win_amd64.whl`、`zig/quirewise-zig-0.10.0-win-x64.zip`、`c/quirewise-c-sdk-0.10.0-win-x64.zip` |
| linux-x64 | `Quirewise 0.10.0 (linux-x64, native, zig x86_64-linux-gnu)` |
| macos-arm64 | `quirewise-0.10.0-py3-none-macosx_11_0_arm64.whl` 等 |

三个 job 均完成构建 → CLI 冒烟 → `verify_release` → 产物上传；Windows native/full
版本号、wheel 名、Zig 包名全部为 0.10.0。

## 10. linux-arm64 交叉构建校验（2026-12-11，第 116 轮）

```bash
# 切换 Zig target 时必须使用干净的 build 目录（CMake 缓存会锁住上一次的
# 编译器/目标三元组），先删除 .dist-build/native。
python tools/build_release.py --workspace ../Quirewise --flavor native \
  --zig-target aarch64-linux-gnu --platform linux-arm64 \
  --skip-tests --skip-python --skip-zig
```

产物：

| 文件 | 大小 |
|---|---|
| `cli/quirewise-0.10.0-linux-arm64.zip` | 4.4 MB |
| `c/quirewise-c-sdk-0.10.0-linux-arm64.zip` | 16.1 MB |
| `manifest.json` / `sbom.cdx.json` / `SHA256SUMS` | — |

校验（读 ELF 头）：

- CLI：`\x7fELF`、class 2（64 位）、`e_machine = 0xB7`（AArch64）；
- C SDK：21 个库（静态 + `libquirewise_capi.so`）；
- SHA256SUMS 与文件一致。

**边界**：本机是 Windows 宿主，只做**构建与产物结构校验**；运行冒烟需要
aarch64 环境（后续可用 ubuntu + qemu-user 或 arm64 runner 补运行时验证）。

## 11. linux-arm64 CI（2026-12-11，第 116 轮收尾）

`release.yml` 新增 `linux-arm64` job（`ubuntu-24.04-arm` 原生 arm64 runner）：

- 构建 native flavor（CLI、C SDK、wheel、Zig 包）；
- CLI 冒烟（`--version`、txt→PDF）；
- `verify_release` 全量校验（CLI / C SDK / wheel / Zig）。

运行 `48871215109`（`flavor=native`）：

```
windows     completed success
linux       completed success
linux-arm64 completed success
macos       completed success
```

过程中修复两个真实问题：

1. `platform_tag()` 未归一化 Linux 架构（aarch64 → linux-aarch64，产物与冒烟
   路径不一致）→ 统一走 `_normalize_arch`；
2. `wheel_platform()` 对非 x64 平台回退成 `linux_x86_64`，导致 arm64 上
   pip 拒绝安装 → 映射为 `manylinux_2_28_aarch64`（armv7/riscv64 同步）。

至此 arm64 从“仅交叉构建可验证”升级为**原生构建 + 运行冒烟 + 全量校验**。

## 12. 0.11.0 发布验收（2026-12-11，第 117 轮）

`VERSION` 0.9.0 → 0.10.0 → **0.11.0**。本轮汇总以下变更：

- ICC：mAB A 曲线/可选 B 曲线、CLUT 精度偏移修复、mBA B/M/A 曲线、
  RGB mAB（A/CLUT/M/矩阵/B）、RGB/CMYK 矩阵；
- JPX：4 分量无 alpha 明确返回 `UNSUPPORTED`；`qwjp2_decode_status` 补实现；
- 文本层：`char_quads` use-after-free 修复（font cache），示例覆盖 runs+quads；
- 平台：linux-arm64 原生 CI（构建 + 冒烟 + verify_release），四平台矩阵完整。

### 本地（Windows）

| 步骤 | 结果 |
|---|---|
| `build_release.py --flavor native` | rc=0（含 CTest） |
| `build_release.py --flavor full` | rc=0（含 CTest） |
| `verify_release.py dist/0.11.0/win-x64` | **verification passed** |
| `verify_release.py dist/0.11.0/win-x64/full` | **verification passed** |

产物：CLI 3.5/5.8 MB、C SDK 12.9/17.7 MB、wheel 3.5/5.8 MB、Zig 9.6/10.9 MB；
`SHA256SUMS` 与 manifest 同步为 0.11.0。

### 四平台 CI

运行 `48877336742`（`flavor=both`）：

```
windows     completed success
linux       completed success
linux-arm64 completed success
macos       completed success
```

日志确认版本一致性：

- `quirewise 0.11.0 (core 0.5.0, ir schema 1.0)`（arm64 CLI 冒烟）；
- `quirewise-0.11.0-py3-none-manylinux_2_28_aarch64.whl`（arm64）；
- `quirewise-0.11.0-py3-none-macosx_11_0_arm64.whl`（macos）；
- Windows native/full 各 job 的 CLI/wheel/Zig 名称均为 0.11.0。

### 结论

**通过**：四平台构建、冒烟、`verify_release` 全绿；版本、清单、SBOM 与校验和一致。

## 13. 0.12.0 发布验收（2026-12-11，第 124 轮）

0.12.0 汇总第 118–123 轮：

- **健壮性**：fuzz 发现的 ICC 图像尺寸不一致堆损坏已修复
  （`pixels*components <= payload_size` 前置校验 + 未编码图像跳过）；
  新增 view 与 raster 两套确定性变异冒烟并纳入 CI；
- **JP2**：CMYK 形态最小码流夹具锁定 `UNSUPPORTED`；
- **ICC**：mBA A 曲线、RGB mAB（矩阵）等收尾；
- 版本、清单、SBOM、校验和同步至 0.12.0。

### 本地（Windows）

| 步骤 | 结果 |
|---|---|
| `build_release.py --flavor native` | rc=0（含 CTest） |
| `build_release.py --flavor full` | rc=0（含 CTest） |
| `verify_release.py dist/0.12.0/win-x64` | **verification passed** |
| `verify_release.py dist/0.12.0/win-x64/full` | **verification passed** |

### 四平台 CI

运行 `48895439987`（`flavor=both`）：

```
windows     completed success
linux       completed success
linux-arm64 completed success
macos       completed success
```

日志确认产物为 `quirewise-0.12.0-*`（wheel/zip/CLI 冒烟）。

### 结论

**通过**：四平台构建、冒烟与 `verify_release` 全绿；健壮性修复进入发布。

## 14. 0.13.0 发布验收

- `VERSION` = 0.13.0；本地 `win-x64` native/full 构建与
  `verify_release.py` 均通过；
- CI run `48916714879`：**windows / linux / linux-arm64 / macos 四平台全绿**；
- 产物：`quirewise-0.13.0-win-x64` / `linux-x64` / `linux-arm64` /
  `macos-arm64`，含 native 与 full 变体、Python wheel、Zig 包、SBOM、
  SHA256SUMS。

### 本轮包含的行为变化

- `read --text`：8.8 s → ~0.45 s（字面量分配修复）；
- `read --json --no-glyph-images`：12.8 s/120.5 MB → 1.27 s/19.1 MB；
- `read --json` 仍为完整 IR（含字形回退图）；
- 新增 `cli_text_scale` 回归测试。

### 修正项

0.13.0 的 CLI 版本输出会显示 `core 0.5.0`：`QW_CORE_VERSION_STRING` 是
`base.h` 里的硬编码常量，未跟随包版本。已在 0.17.0 改为由 CMake
`PROJECT_VERSION` 注入（`target_compile_definitions`），下一版输出
将显示正确的 core 版本。

## 15. R10 平台矩阵证据（0.13.0）

CI run `48916714879` 日志摘录：

| 平台 | 构建行 | 验证 |
|---|---|---|
| win-x64 | `Quirewise 0.13.0 (win-x64, native, zig x86_64-windows-gnu)` | verify_release 通过 |
| linux-x64 | `Quirewise 0.13.0 (linux-x64, native, zig x86_64-linux-gnu)` | verify_release 通过 |
| linux-arm64 | `Quirewise 0.13.0 (linux-arm64, native)` | verify_release 通过 |
| macos-arm64 | `Quirewise 0.13.0 (macos-arm64, native)` | verify_release 通过 |

四个平台均运行 CLI 冒烟（版本、读取、文本输出）。本期矩阵覆盖 **四个桌面
平台**；iOS / Android 需独立立项（NDK/Xcode 工具链与产物形态不同），
不计入 R10 的缺口。

## 16. 0.14.0 发布验收

- `VERSION` = 0.14.0，tag `v0.14.0`；
- 本地 `win-x64` native/full 构建与 `verify_release.py` 均通过；
- CI（tag 触发）：

| workflow | 运行 | 结果 |
|---|---|---|
| release-build | `48933706704` | **success**（release job + 8 个 cli-matrix 目标） |
| zig-release | `48933706694` | **success**（windows / linux / linux-arm64 / macos） |

release-build 覆盖的 CLI 目标：win-x64、win-arm64、linux-x64、linux-arm64、
linux-armv7、linux-riscv64、macos-x64（另含 release 汇总 job）。

### 版本字符串验证

0.14.0 的 CLI 冒烟输出：

```
quirewise 0.14.0 (core 0.17.0, ir schema 1.0)
```

确认上一轮修复生效：core 版本由 CMake `PROJECT_VERSION` 注入，不再是
硬编码的 `core 0.5.0`。

### 产物

`win-x64` 下含 `cli/`、`c/`、`python/`、`zig/` 与 `full/`；
组件 commit 记录在 `manifest.json`（pdf `01ba4e8`、view `f6b21d1`、
render `8e28bfc`、cli `797ce50`、core `6ccc258`）。

## 17. 0.14.1 发布验收（2026-12-12）

0.14.1 是补丁版：修复纯文本 PDF 光栅空白（第 143 轮），不引入新格式能力。

- `VERSION` = 0.14.1，tag `v0.14.1`；
- 本地 `win-x64` native/full 构建与 `verify_release.py` 均通过；
- CLI 冒烟：`quirewise 0.14.1 (core 0.17.0, ir schema 1.0)`，full 63 providers。

| 步骤 | 结果 |
|---|---|
| `build_release.py --flavor native` | rc=0，CTest **99/99** |
| `verify_release.py dist/0.14.1/win-x64` | **verification passed** |
| `build_release.py --flavor full` | rc=0，CTest **144/144** |
| `verify_release.py dist/0.14.1/win-x64/full` | **verification passed** |

### 本轮包含的行为变化

- `quirewise-pdf` 0.16.0：sfnt 探测接受 Apple 旧标记 `true`/`typ1`；cmap 增加
  Macintosh (1,0) format 0 与 format 6，Unicode 子表优先、Mac 兜底；
- `quirewise-pdf-render` 0.42.0：字符码无可打印 UTF-8 时仍发出 TEXT op；
- `quirewise-pdf-raster` 0.57.0：`simple-tounicode.pdf` 像素 golden
  `nonbg=0` → `nonbg=453`，新增非空白回归；README 删除过时的“暂不支持”清单。

### 产物与校验

组件 commit：pdf `da0ec66`、render `6ddf436`、raster `01c783f`、view
`f6b21d1`、cli `797ce50`、core `6ccc258`。产物大小与 SHA-256 见
[V0.14.1_RELEASE_2026-12-12.md](../../reports/V0.14.1_RELEASE_2026-12-12.md)。

### 交叉验证

`simple-tounicode.pdf` 经 LumaLeaf 的 `qwv_*` shim（本机构建 DLL）得 453 暗像素、
bbox `(58,72,178,86)`，与 MuPDF（`-A 0`）一致；LumaLeaf `native` CI run
`48942025937` 的 windows-x64 / linux-x64 均通过。

### 四平台 CI

tag `v0.14.1`：

| workflow | 运行 | 结果 |
|---|---|---|
| `release-build` | `48943667925` | **success**（windows / linux / linux-arm64 / macos） |
| `zig-release` | `48943667946` | **success**（7 个 CLI 目标 + release） |

GitHub Release `v0.14.1` 含 7 个跨平台 CLI 附件；产物冒烟
`quirewise 0.14.1 (core 0.17.0, ir schema 1.0)`。

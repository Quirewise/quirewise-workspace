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

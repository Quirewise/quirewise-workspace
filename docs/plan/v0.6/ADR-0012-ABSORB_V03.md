# ADR-0012：吸收 v0.3，移除桥接与 vendor

> 状态：**已接受（Accepted）**
> 日期：2026-11-26
> 决策者：项目所有者
> 关联：`V0.6_PLAN.md`、`OWNERSHIP_MATRIX.md`

## 背景

v0.4 是一次破坏性契约重写。为了不丢掉 v0.3 的格式广度，v0.4/v0.5 采用了
“恢复 v0.3 源码 + 桥接包 + 符号前缀 + 发布仓库 vendoring”的过渡方案。

这个方案完成了它的历史任务，但继续保留会变成结构性债务：

- `legacy/v0.3`：18 个库、402 个 C 文件、约 17.2 万行；
- 12 个桥接包、12 个 `legacy_*_bridge.c`、约 2,088 行 shim；
- 发布仓库又复制 17 个 v0.3 包到 `vendor/v03`；
- 49 处 CMake 仍引用 `.tmp/v03-install` 或 `legacy/v0.3`；
- 5 个包依赖 objcopy/`prefix_legacy.py` 改写符号；
- 同一能力存在两份实现（core XML vs v0.3 data XML、v0.5 ebook vs v0.3 ebook、
  v0.5 office vs v0.3 document）。

结论：这不是目标架构，只是迁移脚手架。必须把 v0.3 的**能力**吸收进 v0.5 的
包边界，然后删除 v0.3 的**存在形式**。

## 决策

采用**归并式吸收**：

1. 一个能力只有一个包、一份源码、一个符号命名空间；
2. 不保留 `legacy/v0.3` 作为构建输入；
3. 不保留 `vendor/v03` 作为发布输入；
4. 不保留桥接包、`legacy_*_bridge.c`、`QUIREWISE_LEGACY_*`、objcopy；
5. 包数量从 20 收敛到约 15，依赖形成 DAG；
6. 所有既有的 provider/格式/测试/证据必须保留，不允许以“重构”为由降级。

## 目标包（15）

| 包 | 职责 | 吸收来源 |
|---|---|---|
| `quirewise-base` | 基础原语：状态/缓冲/格式 ID、压缩、加密、字符集 | v0.3 runtime、compression、crypto、charset |
| `quirewise-core` | IR v1、provider 契约、registry、JSON/XML/ZIP/flate | 现有 core |
| `quirewise-txt` | TXT/HTML/Markdown + 标记文本 | 现有 txt + v0.3 text |
| `quirewise-pdf` | PDF 读写/合并/加密 | 现有 pdf + v0.3 document 的 PDF 后端 |
| `quirewise-office` | DOCX/ODT/PPTX/ODP/XLSX/ODS/XLS/EML/HWPX | 现有 office + v0.3 spreadsheet + office-extras + document 的 office 后端 |
| `quirewise-ebook` | EPUB/FB2/MOBI/AZW3/MDX/HTMLZ/TXTZ/PMLZ | 现有 ebook + v0.3 ebook + ebook-extras |
| `quirewise-image` | JPEG/PNG/GIF/BMP/TIFF/WebP/QOI/JP2 等 | v0.3 image |
| `quirewise-page` | DjVu/UVZ/PDG/PDG 目录/CAJ/CEB/PDZ/CBZ/CBR/CB7 | v0.3 page、pdg、comic + 现有 page |
| `quirewise-archive` | ZIP/RAR/7z/TAR 等容器 | v0.3 archive |
| `quirewise-data` | JSON/YAML/XML/CSV/TSV/OPML/DocBook | v0.3 data |
| `quirewise-vector` | SVG/SVGZ/DXF/DWG | v0.3 vector |
| `quirewise-media` | 音频元数据/解密 + 字幕 | v0.3 audio + subtitle |
| `quirewise-xps` | XPS FixedPage | 现有 xps |
| `quirewise-cli` | 组合根 | 现有 cli |
| `quirewise-conformance` | 语料/runner/oracle | 现有 conformance |

删除的包目录：`quirewise-text`、`quirewise-spreadsheet`、`quirewise-ebook-extras`、
`quirewise-office-extras`、`quirewise-audio`、`quirewise-subtitle`、
`quirewise-comic`。它们的 provider 与测试并入上表的目标包。

## 吸收原则

### 1. 源码级命名空间

移植时对**标识符**做一次性改名，而不是对静态库做 objcopy：

- `QwStatus` → `QwBaseStatus`（共享基础类型）
- `qw_<lib>_*` → `qw<target>_*`
- `Qw<Lib>*` → `Qw<Target>*`
- `QW_<LIB>_*` → `QW<TARGET>_*`
- 头文件移动到目标包的 `include/quirewise/<target>/`
- `#include "quirewise/<old>.h"` → 目标包路径

改名工具必须跳过字符串、注释、系统头；改名后由编译器与测试验证。

### 2. 禁止二进制改写

不引入新的 objcopy/nm/prefix 规则。符号冲突必须在源码层解决：同一能力合并，
不同能力使用不同包前缀。

### 3. 重复实现裁决

| 能力 | 保留 | 删除 |
|---|---|---|
| XML/JSON | core（v0.5 实现） | v0.3 data 的重复 XML 解析（仅保留 data 格式适配） |
| ZIP/容器 | core 的 ZIP + archive 的格式层 | 两份独立 ZIP 实现 |
| Ebook | v0.5 ebook 为主干 | v0.3 ebook 只贡献 extras 格式 |
| Office | v0.5 office 为主干 | v0.3 document 只贡献未覆盖的后端 |
| 文档流水线 | v0.5 provider/IR | v0.3 document generic pipeline、pipeline、app |

### 4. 依赖 DAG

```text
base
core
txt      → base + core
pdf      → base + core
data     → base + core
archive  → base + core
image    → base + core
vector   → base + core + data
page     → base + core + image + archive
office   → base + core + archive + image
ebook    → base + core + archive + data + txt + image
media    → base + core
xps      → core
cli      → all providers
conformance → cli
```

`office` 与 `ebook` 不允许互相依赖；v0.3 document 中跨家族的转换代码只保留
provider 真正需要的那部分。

## 保留成果的验收

迁移不是“重写功能”，而是“搬家 + 适配”。每个阶段必须保持：

- 54 providers / 111 format ids 不变；
- conformance 109/109、5,044 checks；
- 工作区 CTest 35/35；
- 被吸收包的 CTest 数量不低于当前 vendored 栈（210 项）；
- native/full 四类产物与 `verify_release.py` 全绿；
- 真实样本验收结论不变（PDZ 合成、KF8/HuffCdic 显式不支持）。

## 后果

- 正面：单一源码、可读依赖、无符号 hack、发布仓库只做打包。
- 代价：一次性大迁移（约 17 万行），需要分阶段、可回退、每阶段跑回归。
- 非目标：不新增格式、不提升质量等级、不做性能优化；只做架构吸收与等价验证。

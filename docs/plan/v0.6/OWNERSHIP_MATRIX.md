# v0.6 所有权矩阵（v0.3 → 目标包）

> 基线：2026-11-25，v0.5.0，54 providers / 111 format ids。
> 规则：每一项必须标 `absorb`（源码并入）、`merge`（并入已有包）、
> `dissolve`（拆解后只保留 provider 需要的部分）或 `drop`（确认无运行时价值）。
> 未经此矩阵确认的源码不得删除。

## 1. v0.3 库

| v0.3 库 | 文件数 | C LOC | 目标 | 动作 | 说明 |
|---|---:|---:|---|---|---|
| `quirewise-runtime` | 1 | 7 | `quirewise-base` | absorb | 状态/缓冲/格式 ID/页面文档契约 |
| `quirewise-compression` | 8 | 2,821 | `quirewise-base` | absorb | inflate/deflate/CRC/Adler/LZMA/XZ/7z |
| `quirewise-crypto` | 12 | 2,233 | `quirewise-base` | absorb | MD5/RIPEMD/AES/SHA-2/Blowfish/TEA/PDG |
| `quirewise-charset` | 1 | 698 | `quirewise-base` | absorb | 编码转换与表 |
| `quirewise-data` | 13 | 16,239 | `quirewise-data` | absorb | JSON/YAML/XML/CSV/OPML/DocBook 适配 |
| `quirewise-archive` | 14 | 3,871 | `quirewise-archive` | absorb | ZIP/RAR/7z/TAR 容器 |
| `quirewise-image` | 62 | 29,224 | `quirewise-image` | absorb | JPEG/PNG/GIF/BMP/TIFF/WebP/JP2 等 |
| `quirewise-page` | 15 | 5,392 | `quirewise-page` | absorb | DjVu/UVZ/PDG/CAJ/CEB/PDZ |
| `quirewise-pdg` | 21 | 6,012 | `quirewise-page` | absorb | PDG 解码/密钥/目录书细节 |
| `quirewise-comic` | 2 | 671 | `quirewise-page` | merge | CBZ/CBR/CB7 provider |
| `quirewise-vector` | 9 | 7,628 | `quirewise-vector` | absorb | SVG/DXF/DWG |
| `quirewise-spreadsheet` | 9 | 5,547 | `quirewise-office` | merge | XLS/CSV/TSV sheet provider |
| `quirewise-text` | 18 | 11,113 | `quirewise-txt` | merge | RTF/AsciiDoc/Fountain 等标记文本 |
| `quirewise-ebook` | 22 | 6,843 | `quirewise-ebook` | absorb | v0.3 ebook 主干，保留 extras |
| `quirewise-audio` | 142 | 25,926 | `quirewise-media` | absorb | 26 种音频容器/解密/元数据 |
| `quirewise-subtitle` | 10 | 5,839 | `quirewise-media` | absorb | 9 种字幕读写 |
| `quirewise-document` | 35 | 39,144 | `quirewise-pdf` / `quirewise-office` / `quirewise-image` | dissolve | 见 §3，禁止整体搬家 |
| `quirewise-pipeline` | 8 | 2,967 | — | drop | 旧 app 级流水线，v0.5 IR 已替代 |
| `quirewise-app` | — | — | — | drop | 旧 CLI；行为由 `quirewise-cli` + conformance 覆盖 |

## 2. 现有桥接包

| 包 | 目标 | 动作 | 备注 |
|---|---|---|---|
| `quirewise-image` | `quirewise-image` | replace | 删除 `legacy_image_bridge.c`，源码直接进包 |
| `quirewise-archive` | `quirewise-archive` | replace | 删除 `legacy_archive_bridge.c` |
| `quirewise-data` | `quirewise-data` | replace | 删除 `legacy_data_bridge.c` + objcopy |
| `quirewise-page` | `quirewise-page` | replace | 删除 `legacy_page_bridge.c`；并入 pdg/comic |
| `quirewise-vector` | `quirewise-vector` | replace | 删除 `legacy_vector_bridge.c` + objcopy |
| `quirewise-text` | `quirewise-txt` | merge | 删除目录，provider/测试迁入 txt |
| `quirewise-spreadsheet` | `quirewise-office` | merge | 删除目录，XLS provider 迁入 office |
| `quirewise-ebook-extras` | `quirewise-ebook` | merge | 删除目录，MDX/HTMLZ/TXTZ/PMLZ 迁入 ebook |
| `quirewise-office-extras` | `quirewise-office` | merge | 删除目录，EML/HWPX 迁入 office |
| `quirewise-comic` | `quirewise-page` | merge | 删除目录，comic provider 迁入 page |
| `quirewise-audio` | `quirewise-media` | merge | 新建 media，吸收 audio |
| `quirewise-subtitle` | `quirewise-media` | merge | 新建 media，吸收 subtitle |
| `quirewise-xps` | `quirewise-xps` | keep | 纯 in-tree，无 v0.3 依赖 |

## 3. `quirewise-document` 拆解

`document` 是 v0.3 的聚合层，直接并入任何一个包都会造成环依赖。按后端拆：

| 源目录/文件 | 目标 | 动作 |
|---|---|---|
| `src/formats/email/*`（EML/MSG） | `quirewise-office` | absorb |
| `src/formats/hwpx/*` | `quirewise-office` | absorb |
| `src/formats/docx|odt|pptx|odp|xlsx|ods` 中 office-extras 实际调用的路径 | `quirewise-office` | 仅保留被调用函数，其余以 v0.5 office 为准 |
| `src/backends/pdf_*`、`pdfa_profile.*` | `quirewise-pdf` | absorb（仅 v0.5 PDF 尚未覆盖的合并/PDF-A/JBIG2/CCITT 路径） |
| `src/backends/pdf_jbig2.c`、`pdf_ccitt.c`、`pdf_jpx` | `quirewise-pdf` | absorb |
| `src/core/png_encoder.*` | `quirewise-image` | absorb |
| `src/core/convert_*`、`format_registry.*`、`writer_registry.*` | — | drop（v0.5 IR/registry 替代） |
| `src/core/*_document.h` 适配层 | 各目标包 | dissolve，只保留结构定义 |
| `src/formats/archive/zip_native.*` | `quirewise-archive` | 先比对 core/archive，重复则 drop |

文件级清单由 `tools/absorb_v03.py --matrix document` 生成，P4 开始前必须逐文件
签核，禁止“整目录搬进 office”。

## 4. 格式/Provider 保留清单

迁移不得改变以下公开能力：

- native providers：14
- full providers：54
- format ids：111
- 页面族：DjVu、UVZ、PDG、PDG 目录、CAJ、CEB、PDZ
- 电子书：EPUB、FB2、MOBI、AZW3、MDX、HTMLZ、TXTZ、PMLZ
- Office：DOCX、ODT、PPTX、ODP、XLSX、ODS、XLS、EML、HWPX
- 图像 16 读 / 12 写；字幕 9/9；数据 8/4；文本 9；漫画 4；归档 4；
  音频 26；矢量 3；XPS 1

## 5. 删除清单（最终）

```text
legacy/v0.3/                    # 整个目录
Quirewise-dist/vendor/v03/      # 整个目录
Quirewise-dist/vendor/external-consumer-template/  # 测试 fixture 迁入包后删除
libraries/quirewise-text/
libraries/quirewise-spreadsheet/
libraries/quirewise-ebook-extras/
libraries/quirewise-office-extras/
libraries/quirewise-audio/
libraries/quirewise-subtitle/
libraries/quirewise-comic/
所有 legacy_*_bridge.c / .h
所有 QUIREWISE_LEGACY_* CMake 变量
tools/prefix_legacy.py（各包）
objcopy/nm 符号改写规则
```

删除前必须满足 `V0.6_PLAN.md` 的阶段门。

# Quirewise

Quirewise 是一个纯 C11、MIT 许可的文档转换工具链，运行时零第三方依赖。
当前发布版本 **0.8.0**（Zig 交叉编译）：native CLI 覆盖 Linux x64/arm64/
armv7/riscv64、Windows x64/arm64、macOS x64；full flavor 63 providers 提供
Windows x64 的全套产物。源码树由 **16 个包**组成，不再包含 `legacy/`、
`vendor/`、桥接 shim 或 objcopy。

> 状态：**0.8.0 已发布**。native flavor 14 providers，full flavor
> 63 providers / 154 format ids / 43 write targets；PDF 支持合并/拆分、
> PDF/A-1b/2b/3b、CCITT 与 JBIG2（generic 读写 + 符号/文本/refinement/Huffman/halftone 读）位图。
> 发布说明见 [RELEASE_NOTES_v0.8.0.md](RELEASE_NOTES_v0.8.0.md)。

## 架构

### 三动词与 Document IR v1

```text
quirewise read    INPUT [options]              # IR v1 JSON、metadata 或 text
quirewise write   IR_JSON --to TARGET -o OUT   # 把视图写成目标格式
quirewise convert INPUT --to TARGET -o OUT     # read + project + write
quirewise merge   A.pdf B.pdf -o OUT           # 对象级合并
quirewise split   IN.pdf --pages A-B -o OUT    # 对象级拆分
quirewise --providers                          # 机器可读能力矩阵
```

Repair 是 read 模式（`--repair R1|R2|R3`），不是独立动词。验证由
`quirewise-conformance` 包负责，也不是动词。

IR v1 有四种视图：**Flow / Fixed / Presentation / Sheet**。文档由 arena
持有，`qw_document_builder_finish` 后不可变；JSON 规范化且确定（无时间戳、
UUID、随机值）。Core 负责视图投影和 loss 计算。

### Provider 契约

每个 provider 声明：

- 可读格式、扩展名、magic、视图
- tier（T1/T2/T3）与 quality（A/B）
- read 的 repair 等级
- write 目标、接受的视图、原样保留的能力、loss
- 路径读取描述（目录书、多文件页面源）

CLI 的 `--providers` 直接由 registry 生成，和运行时注册保持一致。

## 包结构

16 个包，均为独立 git 仓库：

| 层 | 包 | 职责 |
|---|---|---|
| 内核 | `core` | IR、registry、verbs、投影、repair、report、ZIP/XML/flate |
| 基础 | `base` | runtime、status、compression、crypto、charset、page contract |
| Native | `txt` | TXT/HTML/Markdown + RTF/AsciiDoc/LaTeX/Org/RST/Textile/Typst/MediaWiki/Man |
| Native | `pdf` | PDF 读写、加密、R3、字体/CJK |
| Native | `office` | DOCX/ODT/PPTX/ODP/XLSX/ODS + XLS/CSV/TSV + EML/HWPX |
| Native | `ebook` | EPUB/FB2/MOBI/AZW3 + MDX/HTMLZ/TXTZ/PMLZ |
| 扩展 | `image` | 44 种图像读、12 种写（含 16-bit PSD/PSB/SGI/JP2、EXR RLE/ZIP/PIZ/PXR24/B44/B44A/DWA） |
| 扩展 | `page` | DjVu/UVZ/CAJ/CEB + CBZ/CBR/CB7/CBT |
| 扩展（私有） | `pdg` | PDG/PDZ reader、路径书、crypto、fixture；仅依赖 page |
| 扩展 | `archive` | ZIP/TAR/7z/RAR |
| 扩展 | `data` | JSON/JSONL/YAML/TOML/VCF/XML/OPML/IPYNB，8 读 / 4 写 |
| 扩展 | `vector` | SVG/SVGZ/DXF/DWG |
| 扩展 | `media` | 26 种音频元数据，9 种字幕读写 |
| 扩展 | `xps` | XPS |
| 工具 | `cli` | 三动词、路径读取、provider 矩阵、repair/pages |
| 验证 | `conformance` | 109 条语料用例、runner、schema |

v0.3 的 text、spreadsheet、ebook-extras、office-extras、audio、subtitle、
comic 已分别并入 txt、office、ebook、media、page；通用 crypto 并入 base，
PDG 专用 crypto 并入私有 pdg。

## 能力

### native flavor（14 providers）

```text
txt, html, md, pdf, docx, odt, pptx, xlsx, ods, odp,
epub, fb2, mobi, azw3
```

### full flavor（63 providers / 151 format ids / 43 write targets）

| 类别 | 能力 |
|---|---|
| 文档 | T1 文档格式 + XLS/CSV/TSV + EML/HWPX + MDX/HTMLZ/TXTZ/PMLZ |
| 图像 | PNG/JPG/BMP/TIFF/GIF/WebP/JP2/PSD/PSB/TGA/QOI/PNM/PAM/HDR/SGI/PCX/DCM/ICO/CUR/DDS/PFM/RAS/WBMP/XBM/XPM/MNG/MIFF/EXR；12 个写目标 |
| 字幕 | SRT/VTT/LRC/ASS/SSA/SAMI/SUB/SCC/TTML；9 读 9 写 |
| 数据 | JSON/JSONL/YAML/TOML/VCF/XML/OPML/IPYNB；4 个写目标 |
| 页面/漫画 | DjVu/UVZ/CAJ/CEB + CBZ/CBR/CB7/CBT |
| PDG/PDZ（私有包） | PDG 单页/目录书、PDZ 容器 |
| 其他 | 归档、矢量、音频、XPS |

T2/T3 是能力覆盖，不等同于 T1 的 repair/认证等级。

### PDF 专项（v0.8）

| 能力 | 说明 |
|---|---|
| 合并/拆分 | 对象级复制页面与资源，保留版式；加密源拒绝，需先解密 |
| PDF/A | `--profile pdf/a-1b\|pdf/a-2b\|pdf/a-3b`；veraPDF 1.30.4 验证合规 |
| CCITT | G4 读（完整 2D 模式）/写（H 模式对）、G3 1D 读/写；扫描页 24bpp→~1bpp |
| JBIG2 | generic region（MQ 模板 0-3/自定义 AT/TPGDON/MMR）写模板 0；读覆盖符号字典/文本/refinement/aggregate/Huffman/halftone 与 random-access，语料见 ADR-0016 |

## 构建

每个包都可以独立构建、测试和安装：

```powershell
cmake -S libraries/quirewise-core -B build/core -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build/core
ctest --test-dir build/core --output-on-failure
```

完整 native / full 产物由同级发布仓库 `quirewise-dist` 构建：

```powershell
cd ..\Quirewise-dist
python tools/build_release.py --workspace ..\Quirewise --flavor native
python tools/build_release.py --workspace ..\Quirewise --flavor full
python tools/verify_release.py --artifacts dist\0.8.0\win-x64
python tools/verify_release.py --artifacts dist\0.8.0\win-x64\full
```

开发期的 55-provider CLI：

```powershell
python tools/build_full_dev.py --workspace ..\Quirewise
```

## 质量证据

| 项 | 结果 |
|---|---|
| full providers | 63 |
| format ids | 151 |
| write targets | 43 |
| conformance | 109/109 cases，5,047 checks（有 PDG）；public 门 105/105 cases |
| CTest | full **101/101**、native **53/53**（含 PDG/PDZ、PDF 组合、CCITT、JBIG2 专项） |
| 构建 | Zig 0.16 `zig cc`；native CLI 7 个目标（Linux x64/arm64/armv7/riscv64、Windows x64/arm64、macOS x64） |
| public CI（无 token） | native + full（62 providers）；full CTest **93/93** |
| PDF/A | veraPDF 1.30.4：1b/2b/3b 对 DOCX/HTML(CJK)/PPTX/EPUB/扫描样本全部合规 |
| CCITT | 1200×1600 扫描 PNG→PDF→PNG 逐像素一致 |
| JBIG2 | 1200×1600 扫描 PDF 15 KB（CCITT 40 KB），mutool 渲染 0 像素差；jbig2-bench/UBC 语料见 ADR-0016 |
| native 发布验证 | Zig 0.8.0：CLI / C SDK / Python wheel / Zig 全绿 |
| full 发布验证 | Zig 0.8.0：CLI / C SDK / Python wheel / Zig 全绿 |
| 活动树 legacy/vendor | 不存在 |

最终吸收报告：[V0.6_ABSORPTION_COMPLETE.md](docs/reports/V0.6_ABSORPTION_COMPLETE.md)。
PDG 拆分报告：[V0.7_PDG_SPLIT.md](docs/reports/V0.7_PDG_SPLIT.md)。
计划与决策：[V0.6_PLAN.md](docs/plan/v0.6/V0.6_PLAN.md)、
[ADR-0012](docs/plan/v0.6/ADR-0012-ABSORB_V03.md)、
[ADR-0013](docs/plan/v0.6/ADR-0013-PDF-DOCUMENT-SCOPE.md)、
[PDG_SPLIT.md](docs/plan/v0.7/PDG_SPLIT.md)。

## 仓库与 CI

- GitHub **18 个仓库**已推送：17 个 public，`quirewise-pdg` private；PDG/PDZ 代码不公开。
- 元仓库 `workspace-ci` 在 Linux/macOS 同时跑 native 与 full；无 `WORKSPACE_TOKEN` 时 full 为 62 providers（无 PDG/PDZ），conformance 排除 pdg/pdz；有 token 时跑 63 providers、PDG/PDZ 标签和完整 conformance。
- 每个包仓库有 `ci.yml`：公开依赖匿名 checkout；有 `WORKSPACE_TOKEN` 时可拉取私有 `quirewise-pdg` 并跑 full。
- 15 个 public 包与 workspace CI（Linux/macOS，native + full-public）在当前 HEAD 全绿。
- `zig-release` 工作流用 Zig 交叉编译 native CLI（7 个目标），`v*` tag 触发并创建 GitHub Release。
- full 55-provider 产物需要私有 `quirewise-pdg`，在 Windows x64 上构建并验证。

## 发布产物

`quirewise-dist/dist/0.8.0/win-x64/` 包含 native 的 CLI、C SDK、Python wheel 和
Zig 包；`full/` 是同一套 55-provider 产物：

```text
cli/       CLI zip（Zig 编译）
c/         C SDK（动态库、静态库、头文件、CMake config、consumer）
python/    Python wheel（ctypes + 内置 capi DLL）
zig/       Zig 包
full/      full flavor（63 providers）
SHA256SUMS, manifest.json, sbom.cdx.json
```

GitHub Release `v0.8.0` 另含 Zig 交叉编译的 native CLI：
`linux-x64`、`linux-arm64`、`linux-armv7`、`linux-riscv64`、`win-x64`、
`win-arm64`、`macos-x64`。跨平台产物为 CLI-only；C SDK / Python wheel /
Zig 包只产出 Windows x64。

Release 附件命名：跨平台 CLI 为 `quirewise-0.8.0-<platform>.zip`；
Windows x64 native 套件带 `quirewise-native-*` 前缀，full 套件带
`quirewise-full-*` 前缀。构建与附件细节见
[V0.8.0_RELEASE_2026-11-30.md](docs/reports/V0.8.0_RELEASE_2026-11-30.md)。

## 边界与已知限制

- 跨平台产物为 CLI-only；C SDK / Python wheel / Zig 包目前只有 Windows x64。
- T2/T3 的语料覆盖不等同于 T1 认证；部分格式只读。
- v0.6 未吸收 v0.3 `document` 的 PDF 合并/PDF-A/JBIG2/CCITT 路径；
  v0.8 以自实现方式补齐合并/拆分、PDF/A、CCITT 与 JBIG2
  （ADR-0014/0015/0016）。历史决策见
  [ADR-0013](docs/plan/v0.6/ADR-0013-PDF-DOCUMENT-SCOPE.md)。
- GitHub 仓库初始全部私有；PDG/PDZ 的公开边界与上传审批见
  [PUBLICATION.md](docs/plan/v0.7/PUBLICATION.md)。
- 旧 v0.5/v0.6 报告保留为历史记录，其中“vendored / bridge”描述是当时状态。

## 许可

MIT。每个包自带 `LICENSE`。安全策略见 [SECURITY.md](SECURITY.md)。

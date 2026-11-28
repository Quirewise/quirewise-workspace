# v0.3 → v0.4 广度移植矩阵

> 目的：把 `legacy/v0.3` 的 18 个旧库按 v0.4 provider 契约接回，保持零运行时依赖、
> 多视图 IR、T1/T2/T3 与“认证/尽力/仅识别”质量词。
> 原则：旧库只作为实现供体；v0.4 公共 API/IR/tier 不变；旧头文件只在桥接层出现。
>
> **进度（2026-11-24）**：image、subtitle、data、text、comic、archive 已接入；
> page 已接入 DjVu/UVZ/单页 PDG/CAJ/CEB/PDZ；vector 已接入 SVG/SVGZ/DXF/DWG；
> audio 已接入 T3/C 元数据识别；spreadsheet 已接入 XLS/XLT/CSV/TSV；
> ebook extras 已接入 MDX/HTMLZ/TXTZ/PMLZ；office extras 已接入 EML/HWPX；
> XPS 已接入。
>
> 真实性说明：CAJ/CEB 已有真实样本验收；PDG 单页与 **PDG 目录书**（v0.5 path
> read）均已实现；PDZ 已改为**成员直读**，合成图像/损坏/负例通过（2026-11-25），
> 但真实 `0x1A` 样本仍缺，`inforule.dat` 页序尚未端到端验证。详见
> `docs/reports/V0.5_PAGE_2026-11-25.md`。

---

## 1. 总表

| 旧库 | 主要格式 | v0.4 provider | 梯队 | IR 视图 | 读 | 写/转 | 修复 | 优先级 |
|---|---|---|---|---|---|---|---|---|
| `quirewise-image` | PNG/JPEG/BMP/TIFF/GIF/WebP/JP2/PSD/TGA/QOI/PNM/HDR/SGI/PCX/DCM/ICO 等 | `image` | T2 | Fixed | ✅ | 图像重编码 | 尽力打捞 | **P0** |
| `quirewise-data` | JSON/JSONL/YAML/TOML/XML/vCard/OPML/IPYNB | `data` | T2 | Flow/Sheet | ✅ | 互转 | — | P1 |
| `quirewise-subtitle` | SRT/VTT/LRC/MicroDVD/TTML/ASS/SSA/SAMI/SCC | `subtitle` | T2 | Flow | ✅ | 互转 | — | P1 |
| `quirewise-text` | RTF/AsciiDoc/LaTeX/Org/RST/Textile/Typst/MediaWiki/Man | `text-legacy` | T2 | Flow | ✅ | 尽力 | — | P1 |
| `quirewise-archive` | ZIP/TAR/7z/RAR | `archive` | T2/T3 | 容器 | ✅ | 容器内文件 | 尽力 | P2 |
| `quirewise-comic` | CBZ/CBT/CB7/CBR | `comic` | T2 | Fixed | ✅ | →PDF | 尽力 | P2 |
| `quirewise-page` | DjVu/CAJ/CEB/UVZ/XPS | `page` | T2/T3 | Fixed | ✅ | →PDF | 尽力 | P2 |
| `quirewise-pdg` | PDG/PDZ | `pdg` | T2 | Fixed | ✅ | →PDF | 尽力 | P2 |
| `quirewise-vector` | SVG/SVGZ/DXF/DWG | `vector` | T2 | Fixed | ✅ | →PDF/TXT | 尽力 | P2 |
| `quirewise-audio` | WAV/AIFF/FLAC/MP3/AAC/OGG/M4A/MKV 等 | `audio` | T3 | 元数据/check | ✅ | ✗ | — | P3 |
| `quirewise-ebook` 的额外格式 | MDX/MDD/PMLZ/TXTZ/HTMLZ/KEPUB | `ebook-legacy` | T2 | Flow/Fixed | ✅ | 旧 writer 可用的目标 | 尽力 | P1 |
| `quirewise-document` 的额外格式 | RTF/EML/MSG/HWPX/XPS；旧 PDF/Office | `office-legacy` | T2 | Flow/Fixed | ✅ | 旧 writer 可用的目标 | 尽力 | P1 |
| `quirewise-spreadsheet` | XLS/CSV/ODS/TSV | `sheet-legacy` | T2 | Sheet | ✅ | CSV/TSV 等 | — | P2 |
| `quirewise-charset` | 编码检测/转换 | core 内部 | — | — | 内部 | — | — | P0（image/text 前置） |
| `quirewise-compression` | DEFLATE/LZMA/XZ/7z | core 内部 | — | — | 内部 | — | — | P0（archive/ebook 前置） |
| `quirewise-crypto` | MD5/SHA/AES/RC4/ZIP 加密 | core 内部 | — | — | 内部 | — | — | P1 |
| `quirewise-runtime` | 状态/缓冲区 | 由 v0.4 core 替代 | — | — | — | — | — | — |
| `quirewise-pipeline` | 旧路由组合 | 由 v0.4 registry 替代 | — | — | — | — | — | — |
| `quirewise-app` | 旧 CLI | legacy CLI（过渡） | — | — | — | — | — | 仅对照 |

> T2/T3 不承诺修复；R1/R2 只给 T1。图像/数据/字幕等旧库能读能写，但按 v0.4 的
> 评级只能是 T2/B 或 T3/C，除非后续补 conformance。

---

## 2. 桥接架构

```text
v0.4 provider (core headers + bridge.h)
        |
        |  neutral C types only
        v
legacy bridge .c (includes old headers)
        |
        v
legacy static libraries (old runtime/compression/...)
```

规则：

1. **头文件隔离**：v0.4 provider 不包含旧头文件；桥接头只用 `stdint.h`/`stddef.h`
   和中性结构体，避免 `QwImage` 等类型冲突。
2. **符号隔离**：先比较 `nm`；若旧库符号与 v0.4 冲突（尤其旧 `document`/`ebook`
   与 v0.4 `pdf`/`office`/`ebook`），用生成的前缀头或静态库重命名隔离。
3. **模型转换**：桥接层把旧模型转成 v0.4 IR；不把旧类型泄漏到 builder/API。
4. **字节所有权**：旧库返回的 buffer 由桥接层复制进 v0.4 arena，然后释放旧 buffer。
5. **失败语义**：旧状态码映射到 v0.4 `QwStatus`/错误分类；部分结果带 warning。
6. **零运行时依赖**：旧库静态链接；不调用外部进程/网络。

---

## 3. 第一批：image

**目标**

- `image` provider 读 PNG/JPEG/BMP/TIFF/GIF/WebP/JP2/PSD/TGA/QOI/PNM/HDR/SGI/PCX/DCM/ICO；
- 读入后生成 `Fixed` 视图：一页，页面尺寸 = 像素（1px = 1pt，T2 约定），
  一个 `QW_FIXED_IMAGE` block，`QwImage.data` 保存原始编码字节，保留 media type/宽高；
- 写目标：PNG/BMP/TIFF/JPEG/WebP/TGA/QOI/PPM/GIF/HDR/SGI/PCX；
- 写：从 Fixed 页取图像 block，源格式匹配则直接复制；否则用旧 codec 解码→编码；
- 读/写确定性、上限、错误分类、conformance 用例。

**为什么先做**

- 恢复一大块被删的广度；
- 给后续 office/ebook/comic/page 提供图像字节能力；
- 直接修复 P0-2 的一半（图像进入 IR，writer 才能嵌入）。

**依赖**

- 旧 `image`、`compression`、`runtime` 静态库；
- 已验证：旧 image/compression/runtime 的 `qw_*` 符号与 v0.4 core 无重叠。

---

## 4. 后续批次

- **data/subtitle/text**：旧模型简单，先按 Flow/Sheet 粗映射；writer 保留旧格式；
- **archive/comic**：archive 作为内部容器；comic 复用 image + archive；
- **page/pdg**：页面解码为 Fixed 图像页；CAJ/PDG 等 T3 只读；
- **vector**：SVG/DXF/DWG 渲染为 Fixed 页或 TXT；
- **audio**：只做 T3 check/元数据；
- **ebook/office extras**：旧 `document`/`ebook` 与新 `pdf`/`office` 符号冲突风险最高，
  需要前缀隔离；先移植 MDX/PMLZ/TXTZ/HTMLZ/RTF/EML/HWPX 等新包没有的 reader。

---

## 5. 完成定义

- 每个 provider 有 descriptor、read/write 函数、tier/quality、loss 声明；
- CLI `--providers` 自动出现，`--list-providers` 的 write 等级与实际 targets 一致；
- 每个格式至少 1 条 committed 语料 + 1 条负面/边界用例；
- 旧 CLI 仍可对照，但 v0.4 CLI 不依赖旧 CLI/旧进程；
- 最后再进入 P0 bug 修复阶段。

# ADR-0015: Bitonal image codecs and PDF/A profiles

- 状态：accepted（v0.8）
- 日期：2026-11-29
- 相关：ADR-0013（PDF document 范围）、ADR-0011（发布）

## 背景

扫描类 PDF（以及 PDG/DjVu/CAJ 转出的页面）是 1 位黑白图。旧 writer 把 PNG
解码成 24 位 RGB 再写入 PDF，一份 A4 300dpi 扫描约 25 MB；reader 也不解码
`CCITTFaxDecode`，扫描页只能当占位块。PDF/A 方面，writer 只接受 2b/3b，
且 XMP 与 `/Info` 不镜像、列表标记的字形不在子集里、链接注释缺 `/F`，
veraPDF 判不合规。

## 决策

1. **在 base 中自实现两个编解码器**，不引入任何外部运行时依赖：
   - `ccitt.[ch]`：ITU-T T.6（G4）解码（完整 2D 模式：P/V/H）与编码
     （horizontal-mode 对）、T.4 一维解码与编码；
   - `png.[ch]`：灰度 8 位 PNG 编码器，用于把解码出的位图带进 IR。
2. **PDF reader**：`CCITTFaxDecode` 图像流按 `/DecodeParms`（`K`、`Columns`、
   `Rows`、`BlackIs1`）解码，按行 stride 展开成灰度 PNG 写入
   `image/png`；`K > 0` 的二维 G3 报 `pdf/image_ccitt_unsupported`，
   损坏流报 `pdf/image_ccitt_damaged`。
3. **PDF writer**：PNG 若所有样本都是 0/255，则编码成 T.6
   `/CCITTFaxDecode` + `/BlackIs1 true`；其余 PNG 仍走 RGB。
4. **PDF/A**：支持 `pdf/a-1b`、`pdf/a-2b`、`pdf/a-3b`：
   - 1b 使用 PDF 1.4 头；
   - XMP 的 `dc:title/creator/description`、`pdf:Producer`、
     `xmp:CreatorTool` 与 `/Info` 完全一致（非 ASCII 的 Info 值用
     UTF-16BE hex 写入）；
   - 链接注释写 `/F 4`；
   - 列表标记（合成文本）在子集构建前收集；
   - 字体中不存在的字符替换为 `?`（`pdf/glyph_substitution`），
     绝不引用 `.notdef`。
5. **验证**：以 veraPDF 1.30.4（开发期 oracle，不进入运行时）作为
   PDF/A 证据；见 `docs/reports/V0.8_PDF_SCOPE.md`。

## 备选方案

- 依赖 zlib/libpng/libtiff：违反"零第三方运行时依赖"，否决。
- 只写不读（或只读不写）CCITT：半套能力没有意义，否决。
- 用 24 位 RGB 写扫描页：体积不可接受，否决。
- 依赖 veraPDF/Java 做运行时校验：只作为开发期 oracle，否决进运行时。

## 影响与限制

- 新增 base 公共头 `quirewise/base/ccitt.h`、`quirewise/base/png.h`。
- CCITT 编码器只发 H 模式对，压缩率低于最优 G4，但实现简单、确定、可解；
  对扫描文本仍有约 4-8 倍相对原始位图的收益。
- JBIG2 已在 ADR-0016 中补齐 generic-region 子集（读/写），
  symbol dictionary / text region 仍不支持，reader 会安全降级为占位块。
- PDF/A 的 `/Info` 值只在 writer 生成时镜像；merge/split 不写 XMP、
  不接受 `--profile`。

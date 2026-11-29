# ADR-0016: JBIG2 generic-region codec

- 状态：accepted（v0.8）
- 日期：2026-11-29
- 相关：ADR-0015（位图编解码与 PDF/A）

## 背景

扫描 PDF 的另一半是 JBIG2（ITU-T T.88 / ISO/IEC 14492）。与 CCITT 相比，
JBIG2 用自适应算术编码（MQ coder）+ 上下文模板，在文本扫描上通常再省
30-60%。v0.8 前 reader 对 `/JBIG2Decode` 只给占位块，writer 也只能 CCITT。

## 决策

在 base 中自实现 JBIG2 的核心子集，不引入任何外部运行时依赖：

1. **MQ 算术编解码器**：T.88 Annex E 的 47 状态概率表、INITDEC/BYTEIN/
   RENORMD/DECODE 与 INITENC/BYTEOUT/RENORME/FLUSH。解码器采用逐字节
   前视 + 位填充（0xFF 前缀）实现，与 jbig2dec/mupdf 的行为一致。
2. **generic region，模板 0**：上下文 16 位——当前行 4 个已解码像素
   （bit 0-3）、A1(3,-1) bit 4、上一行 5 像素 bit 5-9、A2(-3,-1) bit 10、
   A3(2,-2) bit 11、上上行 3 像素 bit 12-14、A4(-2,-2) bit 15；滑窗
   增量更新（与 T.88 6.2.5 及参考解码器一致）。只支持标称 AT 位置。
3. **MMR**：复用 base 已有的 T.6 G4 解码器（JBIG2 的 MMR 即 T.6，1=黑）。
4. **段格式**：page information（type 48）、generic region（36/38/39）、
   symbol dictionary（0）、immediate text region（4/6/7）、end of stripe
   （50）、end of page（49）、end of file（51）、extension（62）；嵌入式与
   顺序组织，支持 referred-to segment、8 字节/13 字节文件头容错、末段
   长度 0xFFFFFFFF、未知页面高度的 striping、区域越界裁剪。解码器按外部
   组合算子（OR/AND/XOR/XNOR/REPLACE）把区域合入页面。
5. **generic region 模板**：模板 0-3、自定义 AT、TPGDON（固定上下文
   0x9B25 的 SLTP 行复制）与 MMR；模板 0 的标称 AT 走流式快速路径，其余
   走逐像素上下文路径。
6. **符号字典 / 文本区域**（算术变体）：实现 Annex A 的整数算术解码
   （IADH/IADW/IAEX/IADT/IAFS/IADS/IAIT/IAAI/IAID 等，每类 512 个上下文）
   与 6.5/6.4 的解码流程；符号位图用 generic region（模板 0/2）解码，
   文本区域按 SBSTRIPS/SBDSOFFSET/REFCORNER/SBCOMBOP 放置符号。符号
   字典支持 referred-to 导入、导出标志覆盖导入符号、空字典，以及
   bitmap coding context used/retained（跨字典复用算术统计）。
7. **refinement**：generic refinement 区域（模板 0/1、RA1/RA2、TPGRON
   的 0x100/0x40 SLTP 上下文）；文本区域 SBREFINE（IARI + IARDW/RDH/RDX/RDY
   与共享 refinement 统计）；符号字典 SDREFAGG 的 refinement（单参考）与
   多符号 aggregate（按 Table 17 复用嵌套 text region）；
8. **Huffman**：Annex B.1-B.15 标准表、符号字典 Huffman（HCDH/DW、
   BMSIZE 集体位图 MMR/raw、导出标志、SDREFAGG 的 refinement/aggregate）、
   文本区域 Huffman（35 个 run-code 长度的符号 ID 码表、FS/DS/DT 标准表、
   内嵌 MQ refinement 数据）。
9. **halftone/pattern**：pattern dictionary（collective bitmap 切分）与
   halftone region（算术 gray bitplanes、skip/组合、pattern 放置）。
10. **random-access**：13 字节文件头 + 头/体分离布局，重排为顺序流后解码。
   intermediate generic/text 区域进入辅助缓冲，immediate refinement
   区域（40/42/43）引用并合入页面。
7. **PDF 集成**：
   - writer：双值 PNG 同时尝试 CCITT G4 与 JBIG2，取更小者；JBIG2 写
     `/JBIG2Decode` + `/BlackIs1 true`；PDF/A 输出仍固定 CCITT（归档
     profile 只接受已认证的路径）。
   - reader：`/JBIG2Decode` 解码为 8 位灰度 PNG；1=黑（与 Ghostscript/
     MuPDF/PDFBox/PDF.js 一致，`BlackIs1` 的实际极性差异被忽略）；支持
     generic region（模板 0-3、自定义 AT、TPGDON、MMR）、striping/未知
     高度、未知末段长度、算术 symbol dictionary（含导入符号与上下文
     复用）+ text region（四角/组合算子/transposed）；`JBIG2Globals`
     全局段与页面流拼接后解码；Huffman/refinement/aggregate/halftone
     给出 `pdf/image_jbig2_unsupported` 告警并保留占位块。

## 备选方案

- 依赖 jbig2dec/mupdf 库：违反零第三方运行时依赖，否决。
- 只写不读（或反之）：半套能力，否决。
- 先做 symbol dictionary / text region：实现量远大于 generic region，
  且本轮已有可验证的通用路径，先交付 generic region，后续按需扩展。

## 验证

- base 单元测试：1×1 到 320×40 的 12 种宽度 × 5 种高度的模式往返、
  确定性、截断/尺寸不符/垃圾流拒绝、手工构造的 MMR 流；真实夹具
  `symbol-dict.jb2`（symbol dictionary + text region）与
  `file-header.jb2`（带 8 字节文件头）逐像素比对。
- PDF 单元测试：JBIG2 图像嵌入 PDF → 打开 → PNG 像素逐位一致；
  符号字典夹具嵌入 PDF 后仍逐像素一致。
- CLI 冒烟（`cli_smoke.py` §34）：内嵌 symbol dictionary + text region
  的 PDF → PNG，与夹具位图逐像素一致。
- CLI 冒烟：大尺寸稀疏扫描 → `/JBIG2Decode` → 转回 PNG 逐像素一致。
- 外部夹具：PDF.js 的 `jbig2_symbol_offset.pdf`（132×14，符号字典 +
  文本区域）与 `perf_codecs_jbig2.pdf`（2550×3300 generic）解码结果与
  Ghostscript 渲染逐像素一致；`jbig2_file_header.pdf` 去掉文件头后与
  Ghostscript 一致。
- jbig2-bench（SerenityOS/T.88 测试集）：28 个 PDF 全部正确解码
  （20 个与 Ghostscript 逐像素一致；`bitmap-refine` 与 PDFBox 一致，
  `manyrefs`/`context-reuse` 与 PDF.js/PDFBox 一致），覆盖模板 1/2/3、
  自定义 AT、TPGDON、组合算子、striping、未知高度、未知末段长度、文本
  四角/transposed、空字典、负 SBDSOFFSET、JBIG2Globals、refinement
  区域/符号 refinement 等；
  `bitmap-symbol-manyrefs`、`bitmap-symbol-context-reuse` 与 PDF.js/PDFBox
  逐像素一致（Ghostscript/MuPDF 对这些文件输出空白/黑页），且
  context-reuse 的符号内容与源 bitmap 裁剪逐像素一致；halftone、
  symhuffrefineone/several 也与 PDFium/PDFBox/Serenity 的输出一致
  （23 个与 Ghostscript 0 差异，5 个 Ghostscript 自身失败）。
- UBC Power JBIG2 测试集：25 个文件中 23 个有效流全部通过（generic 模板 0/MMR、
  模板 1/2/3、自定义 AT、TPGDON、striping/未知高度、符号字典+文本区域、
  文本/符号 refinement、refinement 区域、Huffman 符号字典与文本区域），
  与 jbig2dec 参考输出逐像素一致；042_13/14 是测试集自身标注的无效流
  （042_13 解码 OOB，042_14 违反 7.4.2.1.1 bit12，均无 PDF 查看器可解码）。
- 新增 23 个 jbig2-bench 小夹具（模板 1/2/3、自定义 AT、TPGDON、striping、
  未知长度、符号导入/多引用/空字典、文本组合/transposed、JBIG2Globals、
  generic/符号 refinement、单/多符号 aggregate、基线），全部以同一张
  399×400 位图为期望输出，按 FNV-1a 64 校验。
- 外部 oracle（开发期，不进运行时）：mutool 渲染本文编码器产生的
  JBIG2 流，白色/稀疏/棋盘/1200×1600 文本扫描均 0 像素差；1200×1600
  扫描的 PDF 体积 15,028 字节（JBIG2 流 6,210）vs CCITT 39,643 字节。
- veraPDF：PDF/A 输出仍用 CCITT，1b/2b/3b 全部合规。

## 限制

- 编码器只产出模板 0、无 TPGDON 的 generic region（无损）；不产出符号
  字典或文本区域。
- 解码器不支持 code table segment（53）/自定义 Huffman 表、MMR 编码的
  halftone gray plane 与 halftone skip mask；这些流会安全失败为占位块
  并告警。
- refinement 的参考位图按整幅对齐（GRREFERENCEDX/Y 来自段参数）；未做
  参考位图子区域优化。
- 符号字典的模板仅支持 0/2（文本区域无 refinement）；generic region 支持
  模板 0-3。
- 多页文档需每页独立流（PDF 中本来就是这样）；本实现一次解码一页。

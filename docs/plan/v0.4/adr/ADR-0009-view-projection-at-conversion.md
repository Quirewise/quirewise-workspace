# ADR-0009：转换期的 Fixed→Flow 视图投影

- 状态：Accepted（G2 增量，修订 ADR-0004 的附加视图条款）
- 决策范围：view 兼容转换、PDF 读与写路径
- 关联：`V0.4_PLAN.md` §7.1、§9；`docs/plan/v0.4/CONVERSION_MATRIX.md`；`docs/reports/V0.4_G2_INCREMENT2_2026-11-23.md`

## 背景

ADR-0004 与转换矩阵冻结了“附加视图必须由同一 reader 在同一次读中产出，转换器不做视图合成”。
G2 落地 PDF 时出现一个无法用该条款干净覆盖的场景：

- PDF 的 Fixed 视图（页面、文字坐标）是文本层的真实证据；
- Flow 视图（段落、阅读顺序）不是 PDF 直接携带的信息，而是布局推断；
- 若由 PDF reader 自己再实现一遍行/段/栏推断，会与 core `layout` 引擎重复，且两处结果必然漂移；
- 若 PDF reader 只声明 Fixed，则 PDF→TXT/DOCX/EPUB 等 T1 路径在冻结条款下不可达。

纯视图合成还有一个质量风险：reader 可能伪造 Flow 结构。v0.4 不允许伪造，只允许带损失声明的确定性投影。

## 决策

1. **reader 只声明它真正产出的视图。** PDF reader 的 `read.views` 为 `fixed`；不声明 `flow`。
2. **转换期允许一次受控投影：`fixed → flow`。** 当写目标只接受 `flow`、文档没有 `flow` 但拥有
   `fixed` 时，`qw_write`/`qw_convert` 调用 core 布局引擎（`layout.h`）生成投影文档并写入。
   投影只在内存中发生，不改变原文档，不进入 IR id。
3. **投影必须声明损失。** 报告必须包含 `layout/structural`（Fixed→Flow 重排），并沿用原文档的
   内容特征计算其余损失；无法投影时返回 UNSUPPORTED，不静默降级。
4. **投影必须确定性。** 同一输入、同一选项得到字节一致的投影文档；沿用布局引擎的确定性保证。
5. **不引入反向自动投影。** `flow → fixed` 仍由写入方自报分页/栏近似损失（ADR-0004 §flow 行），
   core 不自动把 Flow 排版成 Fixed。
6. **投影只允许由 core 执行。** 格式包不得各自实现视图合成；否则同一次转换可能出现两套阅读顺序。

## 后果

- PDF→TXT/DOCX/EPUB 等 T1 路径成立，且“Fixed 是证据、Flow 是推断”的边界清晰；
- 转换矩阵的“附加视图同 reader 产出”条款对 PDF 失效，改为“reader 声明原生视图；core 可做一次
  声明式 Fixed→Flow 投影”；
- 投影文档的 provenance 为 `core/layout`，confidence 0.85，读者可据此区分原生 Flow 与投影 Flow；
- 后续 PPTX/XLSX 的 `fixed` 投影到 Flow 目标时可复用同一机制，但需各自通过 conformance 的 T2 行；
- 若未来 PDF reader 具备原生文本层 Flow（不经过核心布局引擎），应优先使用原生 Flow，投影仅作兜底。

## 替代方案（未采用）

- **PDF reader 内重复实现布局**：与 core 引擎重复，阅读顺序不一致风险高。
- **放宽为任意视图合成**：越权且易伪造结构，违反“不发明内容”原则。
- **把 PDF→TXT 降为 UNSUPPORTED**：违背计划中 PDF 作为 T1 文本来源的定位。

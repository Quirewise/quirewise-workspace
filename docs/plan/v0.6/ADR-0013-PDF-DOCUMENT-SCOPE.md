# ADR-0013：PDF document 扩展的吸收范围

- 状态：**Accepted**
- 日期：2026-11-27
- 关联：[ADR-0012](ADR-0012-ABSORB_V03.md)、[V0.6_PLAN](V0.6_PLAN.md)

## 背景

v0.3 `quirewise-document` 里还有一组 PDF 相关路径：PDF 合并、PDF/A、
JBIG2、CCITT。v0.6 的 P4 曾把它们列为 `quirewise-pdf` 的待吸收项。

当前产品对外表面是：

- 三个动词 `read` / `write` / `convert`；
- provider 矩阵中的 PDF 读写、加密、字体/CJK、R1–R3；
- 没有 merge 动词，也没有 PDF/A 输出目标；
- 现有 conformance 语料不覆盖这些 document 扩展路径。

## 决策

**v0.6 不吸收 v0.3 document 的 PDF 合并、PDF/A、JBIG2、CCITT 路径。**

不恢复 `legacy/v0.3`，不新增兼容桥接。若未来产品需要这些能力，在
`quirewise-pdf` 内按当前 IR/provider 契约重新实现，并配套语料与 conformance，
不以恢复旧树的方式引入。

## 理由

1. 这些能力不在当前 54-provider / 111-format 对外矩阵内，吸收它们会扩大
   v0.6 的验证面而没有对应产品入口。
2. `document` 的 PDF 代码与 v0.5 `pdf` 包存在模型和符号重叠，强行合并会
   重新引入桥接式复杂度，违背 ADR-0012 的归并目标。
3. 现有 PDF 读写、加密、字体和 repair 已由 `quirewise-pdf` 独立提供，
   v0.6 的吸收不降低当前对外能力。

## 后果

- v0.6 的 PDF 能力以当前 provider 矩阵为准；
- v0.3 `document` 的独立 PDF 扩展路径不再保留；
- 若要做 merge/PDF-A/JBIG2/CCITT，作为独立的后续特性立项，先定义 CLI/IR
  入口和验收语料。

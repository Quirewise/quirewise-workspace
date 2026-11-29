# ADR-0014: PDF composition as first-class verbs

- 状态：accepted（v0.8）
- 日期：2026-11-29
- 相关：ADR-0008（三动词）、ADR-0013（PDF document 范围）

## 背景

`convert INPUT --to pdf` 走的是 IR 投影：read → 选视图 → 重新排版。它适合
"换格式"，但不适合两种 PDF 自身的操作：

1. **合并**：把多份 PDF 按顺序拼成一份，页内容与字体/图像资源必须原样保留；
2. **拆分**：按页范围导出一份子集，同样要保留对象级内容。

旧行为（`convert in.pdf --pages A-B --to pdf`）会重新排版，正文变成重排的
Flow 文本，页面尺寸、字体和图片都会改变，不属于"拆分"。

## 决策

新增两个动词，**只做对象级复制**，不做重排：

```text
quirewise merge INPUT INPUT [...] -o OUT
quirewise split INPUT --pages A-B -o OUT
```

- 复制页面字典、`/Contents`、`/Resources`、字体/图像 XObject 与 `/Annots`；
  流保留原始编码字节（Flate/DCT/CCITT 等不重新编码）。
- 页面对象按输出顺序重新编号，其余对象按发现顺序编号；`/Parent` 重建，
  注释的 `/P` 重映射，指向未选中页面的引用写成 `null`。
- 加密输入拒绝（`SECURITY`，`pdf/compose_encrypted`）：先解密再组合。
- 大纲、表单字段、标记结构不复制，报告一次
  `pdf/compose_structure_dropped` 警告。
- 输出确定：无时间戳、随机值或文件 ID。
- 公共 API：`qw_pdf_merge()` / `qw_pdf_split()`（`quirewise/pdf/pdf.h`），
  库消费者不需要经过 CLI。

## 备选方案

1. **继续用 convert --pages 拆分**：会把页面重排，丢失版式，否决。
2. **新增 `--merge` 选项而不是动词**：合并的输入是"多个文件"，与三动词的
   "一个 INPUT" 语义冲突；选项会让参数解析和错误信息更含糊，否决。
3. **在 IR 层合并**：需要把每页转成 IR 再重排，同样丢失对象级版式，否决。

## 影响

- 三动词契约扩展为五动词；`read/write/convert` 的语义不变。
- `write.options.profile` 不适用于 merge/split（`--profile` 被拒绝）。
- 页数上限沿用 `QwLimits.max_pages`（合并后的总页数）。
- 测试：`quirewise_pdf_compose`（页面数、内容保留、确定性、越界、加密）。

# 健壮性记录（2026-12-11，第 119–122 轮）

## 1. 已落地：pdf-view 变异 fuzz 冒烟

`libraries/quirewise-pdf-view/tests/pdf_view_fuzz_smoke.c`（0.57.0）：

- 固定种子，3 个夹具 × 80 次变异（截断 + 位翻转）；
- 驱动 open / page_info / page_text / char_quads / images / annotations；
- 240 个输入全部返回且可释放，无崩溃。

## 2. 已修复：ICCBased 图像字典的单字节变异导致堆损坏

第 120 轮发现，第 121 轮最小化为**单字节差异**：

| 文件 | 差异 |
|---|---|
| `repro/pdf-view-heap-corruption.bin` | 相对 `image-icc-mab.pdf` 仅 offset **390**：空格 → `'0'` |

该位置在图像字典中：

```
/Width 2 /Height 1'0' /ColorSpace [/ICCBased 6 0 R]
```

即 `/Height 1` 与 `/ColorSpace` 之间多出一个裸数字 token `0`。

复现：

```powershell
.tmp\build-pdfrender\pdfrenderdump.exe docs\plan\v0.11\repro\pdf-view-heap-corruption.bin
# rc = 0xC0000374 (heap corruption)
```

## 3. 隔离结论

| 操作 | 结果 |
|---|---|
| CLI `read --metadata`（仅解析） | OK，不崩溃 |
| 同结构 `/CalGray` 图像字典做同样的 “空格→0” 变异 | **不崩溃** |
| `/ICCBased` 图像字典做同样变异 | **稳定崩溃** |

因此问题定位到 **ICCBased 图像提取分支**（`qw_pdf_view_image_from_stream` 的
ICCBased 处理），而非通用字典解析或 PDF 结构解析。

已验证的边界：崩溃发生在 ICC 转换函数入口标记之前，说明更可能出在
**profile 对象解析 / 组件数读取 / 缓冲区大小记账**，而不是 mAB/mBA 曲线插值。

## 4. 根因与修复（第 122 轮）

分段标记定位到崩溃发生在 `qw_pdf_view_page_images` 内：

```
PAGE_IMAGES entry page=0
IMG_ENTRY name=Im1
IMG_PAYLOAD size=8
ICCBASED w=2 h=10 bits=8 encoded=0 payload=8
ICCBASED cmyk decode=0 size=277
```

多出的 `0` 让 `/Height` 解析为 **10**，于是 `width*height*components = 80`，
而解码后的 payload 只有 8 字节；CMYK ICC 转换按 20 个像素原地写入 3 字节/像素，
直接越过 `malloc(payload_size)` 的 8 字节缓冲区 → 堆损坏。

修复（`quirewise-pdf-view` 0.58.0）：

1. ICC 转换前要求 `pixels * components <= payload_size`，不满足则不转换；
2. 函数末尾对**未编码**图像做统一校验：样本量与 payload 不符时跳过该图像
   （返回 0），不再把不一致的数据交给渲染层。

回归测试：`tests/data/pdf/image-icc-size-mismatch.pdf`（单字节差异），
断言 `page_images` 返回 OK 且图像被跳过（`count == 0`）。

## 5. 结论

- pdf-view 解析面 fuzz：240 个变异输入无崩溃；
- 渲染前的图像提取路径的堆损坏已修复并有单字节回归夹具；
- raster fuzz 冒烟已重新接入 CI（第 123 轮）：3 个夹具 × 60 次变异，
  全部通过；`alpha-fill` 22/38、`bezier-circle` 33/27、
  `image-icc-mab` 35/25（opened/rejected）。

## 显示列表模糊测试（第 140 轮）

新增 `quirewise_pdf_render_fuzz_smoke`（pdf-render 0.41.0）：

- 种子：`text-lines.pdf`、`annot-square.pdf`、`form-text.pdf`；
- 每个种子 60 次确定性变异（1–4 bit 翻转，偶尔截断）；
- 变异后通过 `qw_pdf_view_open_memory` 打开，最多解析前 3 页为显示列表；
- 断言每个 op 的 `size == sizeof(QwPdfRenderOp)`，并释放全部列表/文档。

首次运行结果：

```
text-lines.pdf: 51 opened, 9 rejected
annot-square.pdf: 39 opened, 21 rejected
form-text.pdf: ...
pdf_render_fuzz: 3 seeds, 60 runs each
```

通过（0.6 s）。覆盖范围：view 解析 → render 解释 → display-list 释放。

## 模糊测试总览

| 目标 | 测试 | 变异数 |
|---|---|---|
| pdf-view | `quirewise_pdf_view_fuzz_smoke` | 3 × 80 |
| pdf-raster | `quirewise_pdf_raster_fuzz_smoke` | 3 × 60 |
| pdf-render | `quirewise_pdf_render_fuzz_smoke` | 3 × 60 |

## 并发引用计数（第 141 轮）

pdf-view 0.59.0：

- `QwPdfViewDoc.refcount` 改为 `atomic_int`，`qw_pdf_view_retain/release`
  可在**不同线程**调用；`allocated` 快照预算计数改为 `atomic_size_t`，
  快照可在任意线程释放；
- 头部契约更新：持有一份引用的线程可并发做只读页面查询；
- 测试 `test_reference_count_threads`：4 线程 × 40 次
  retain → page_count/page_info → release，主线程随后释放最后引用；
  Windows 用 `CreateThread`，POSIX 用 `pthread`。

CTest：`quirewise_pdf_view_test` 通过（0.55 s）。

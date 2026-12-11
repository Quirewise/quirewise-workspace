# 健壮性记录（2026-12-11，第 119–121 轮）

## 1. 已落地：pdf-view 变异 fuzz 冒烟

`libraries/quirewise-pdf-view/tests/pdf_view_fuzz_smoke.c`（0.57.0）：

- 固定种子，3 个夹具 × 80 次变异（截断 + 位翻转）；
- 驱动 open / page_info / page_text / char_quads / images / annotations；
- 240 个输入全部返回且可释放，无崩溃。

## 2. 未修复：ICCBased 图像字典的单字节变异导致堆损坏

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

## 4. 下一轮动作（最高优先级）

1. 在 ICCBased 分支加断言：`/N` 读取、profile 流解码长度、`width*height*components`
   与 payload 长度三者一致性；
2. 用 gdb/DrMinGW 或分段 `fprintf` 定位具体越界写；
3. 修复后补回归测试，并重新提交 raster fuzz 冒烟接入 CI。

## 5. 结论

pdf-view 的解析面 fuzz 已覆盖并通过；**ICCBased 图像字典的单字节变异仍可
触发可复现的堆损坏**，修复前不把 raster fuzz 纳入 CI。复现文件已归档为
最小单字节差异版本。

# 健壮性记录（2026-12-11，第 119–120 轮）

## 1. 已落地：pdf-view 变异 fuzz 冒烟

`libraries/quirewise-pdf-view/tests/pdf_view_fuzz_smoke.c`（0.57.0）：

- 固定种子，3 个夹具 × 80 次变异（截断 + 位翻转）；
- 驱动 open / page_info / page_text / char_quads / images / annotations；
- 240 个输入全部返回且可释放，无崩溃。

## 2. 发现：pdf-raster 变异输入触发堆损坏

第 120 轮尝试把变异冒烟扩到 `qw_pdf_raster_page` 时，确定性输入触发
`0xC0000374`（heap corruption），可稳定复现：

```
repro/pdf-view-heap-corruption.bin   (1023 字节)
```

复现命令（任一即可）：

```bash
# 渲染路径（view 提取 image → 崩溃）
build/quirewise-pdf-render/pdfrenderdump docs/plan/v0.11/repro/pdf-view-heap-corruption.bin

# 光栅路径
build/quirewise-pdf-raster/pdfrasterdump docs/plan/v0.11/repro/pdf-view-heap-corruption.bin
```

两者均以 `0xC0000374` 退出；崩溃发生在 ICC 转换入口标记之前（已用临时
`fprintf` 验证），因此怀疑：

1. `qw_pdf_view_page_images` 对**损坏的 /Length 或 stream 数据**做解码/复制时越界；
2. 或 ICC profile 解码缓冲的尺寸记账与实际写入不一致。

## 3. 下一轮动作

1. 用最小化工具（按字节/按段落删除）把 1023 字节缩到最小复现；
2. 在 `pdf_view.c` 的 `image_from_stream` 与 ICC 转换处加断言/边界检查；
3. 修复后把 raster fuzz 冒烟（本轮已写、已回退）重新提交；
4. 若根因在 pdf 层（stream 解码），在 `quirewise-pdf` 补回归。

## 4. 结论

pdf-view 的解析面 fuzz 已覆盖并通过；**渲染前的图像提取路径仍有一个
可复现的堆损坏**，在修复前不把 raster fuzz 纳入 CI。

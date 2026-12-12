# R1–R17 完成度复核（2026-12-11）

本表以**当前代码与测试**为准，替代 `PDF_VIEW_SDK.md` 第 2 节的初始对照表。
状态含义：**完成** / **部分** / **限制** / **缺失**。

| 需求 | 状态 | 证据 | 剩余差距 |
|---|---|---|---|
| R1 页面句柄 / page_info | **完成（v1）** | `qw_pdf_view_page_info`（MediaBox/CropBox/rotation/user_unit/宽高）、`QwPdfViewDoc` 句柄、`qw_pdf_view_open_{memory,file}` / `close` | 无惰性分页加载（整份文档一次性解析） |
| R2 RGBA8 区域位图 | **完成** | `quirewise-pdf-raster` ABI 3：`qw_pdf_raster_page`、选项（scale/origin/background/viewport/max_pixels/allow_truncated）；57 个像素夹具 | 无 GPU/异步分块输出 |
| R3 矢量显示列表 | **完成** | `quirewise-pdf-render` ABI 22 / 显示列表 20；`pdfrenderdump`；49 个 render golden | 无公开的 JSON/调试导出（故意保持二进制） |
| R4 blob + 字体描述 | **完成（v1）** | `qw_pdf_view_page_images`（raw/encoded payload + mask）、`qw_pdf_view_font_program(_in_scope)`、Type3 CharProc、CFF/TTF 子集化 | 文本提取路径仍把内嵌图像重编码为 PNG（仅该路径） |
| R5 文本层（line_id/quad） | **完成** | `qw_pdf_view_page_text`（runs + `line_id`）、`qw_pdf_view_page_char_quads`（`code` + 四角 + 行内排序）；`TEXT_LAYER.md`；5 个文本夹具 | 双向文本/跨 run 合并未做 |
| R6 outline/link/元数据 | **完成（v1）** | outline、page links、named dest、`/PageLabels`、viewer prefs 均已解析 | 无 |
| R7 加密三态 | **完成** | `LOCKED` / `UNLOCKED` + `WRONG_PASSWORD`（`qw_pdf_view_unlock`）；V5/R5/R6、AES/RC4 | 无 |
| R8 线程与生命周期 | **完成** | arena 非线程安全、构建后只读可并发读；引用计数为 `atomic_int`，retain/release 可跨线程；快照预算计数为 `atomic_size_t`；`test_reference_count_threads` 用 4 线程 × 40 次 并发 retain/查询/release 验证 | ✅ pytest |
| R9 handle 级预算 | **完成（内部）** | `QwLimits` + 每个快照的 `reserved` 计费（page_text/images/annotations/links） | 无公开的“剩余预算”查询 |
| R10 预编译矩阵 | **完成** | **win-x64 / linux-x64 / linux-arm64 / macos-arm64** 四平台 CI（run 48916714879）均完成构建 + CLI 冒烟 + verify_release；产物含 CLI、C SDK、Python wheel、Zig 包 | iOS/Android 不在本期范围（需另行立项）；无 GPU 加速 |
| R11 二进制传输 | **完成** | C API 指针 + 长度，无 JSON/base64 | 无 |
| R12 错误码映射 | **完成** | `qw_status_action()`、`ERROR_MAPPING.md`（13 状态 → 8 动作） | 无 |
| R13 表单/注释渲染 | **完成** | 表单 XObject、注释子类型/外观/`/Matrix`/`/OC`、SAVE/RESTORE 隔离 | 无交互式表单编辑 |
| R14 透明组 / soft mask / blend | **完成** | alpha/`/SMask`/soft mask（scope）/ blend mode / 透明组（隔离、knockout）/ OCG | OCG 在注释外观内的交互未单独测 |
| R15 语料 + golden | **完成** | conformance 323/324、16,238 checks；57 个像素 golden；49 个 render golden | `oracles` 用例需 Python `expat` |
| R16 低 DPI 缩略图 | **完成** | `qw_pdf_raster_thumbnail`（不放大、预算内降采样）、C/Python SDK 封装、release 校验 | 无渐进式缩略图流 |
| R17 viewport + TRUNCATED | **完成** | `has_viewport`/`max_pixels`/`allow_truncated`；`combo-scene.pdf` 组合断言 | 无异步/分块视口 |

## 汇总

- **完成**：R1–R17 全部（R4/R9 有“仅内部”备注；R10 覆盖四个桌面平台）

- **限制**：JPX 4 通道 CMYK（已记录为已知限制，不在 R1–R17；
  `cmyk_4comp_8x8.j2k` 夹具锁定 `UNSUPPORTED` 错误码）
- **缺失**：无

## 关联文档

- `PDF_VIEW_SDK.md`：需求分析、里程碑、历轮记录
- `TEXT_LAYER.md`：R5 API 契约
- `ERROR_MAPPING.md`：R12 映射表

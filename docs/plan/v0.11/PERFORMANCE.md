# 性能基线（2026-12-12，第 125 轮）

## 1. 方法

- 环境：Windows x64，MinGW gcc 15.2，`-O3` 包构建；`cc` 完整构建的 CLI；
- 每次命令取 **5 次中位数**，含进程启动开销；
- 语料：
  - `text-lines.pdf`（小文本页，2.0 MB）；
  - `big.pdf`（由 1200 段文本转换而来，3.5 MB，文本→PDF 路径）；
- 命令：
  - `quirewise read <pdf> --metadata`
  - `quirewise read <pdf> --text -o out.txt --overwrite`
  - `pdfrenderdump <pdf>`（构建显示列表并 dump）
  - `pdfrasterdump <pdf>`（首页光栅化）

复现：

```bash
python docs/plan/v0.11/perf/make_data.py --cli <build>/quirewise-cli/quirewise.exe --out .tmp/perf-data
python docs/plan/v0.11/perf/bench.py \
  --cli <build>/quirewise-cli/quirewise.exe \
  --render <build>/quirewise-pdf-render/pdfrenderdump.exe \
  --raster <build>/quirewise-pdf-raster/pdfrasterdump.exe \
  --data .tmp/perf-data --runs 5
```

## 2. 结果（毫秒，中位数）

| 夹具 | 大小 | read_metadata | read_text | render_list | raster_page |
|---|---|---|---|---|---|
| text-lines.pdf | 2.0 MB | 58.1 | 76.2 | 15.4 | 15.7 |
| big.pdf | 3.5 MB | 75.8 | **23,224** | 207.8 | 67.9 |

## 3. 观察

1. **文本提取是热点**：`big.pdf` 的 `read --text` 约 **23.2 s**，而元数据只需
   75.8 ms、显示列表 207.8 ms、首页光栅化 67.9 ms。耗时随页数增长明显快于
   线性，疑似**按页重复解析/重复加载字体**（PDF 层文本提取为逐页调用，
   字体缓存或跨页复用可能不足）。
2. 小文档开销主要是进程启动（15–76 ms），可接受。
3. 显示列表与光栅化在 big.pdf 上分别为 207.8 ms / 67.9 ms（首页），
   与文本提取不在一个量级。

## 4. 下一步

1. 对 `read --text` 做一次分页计时（前 1/10/50/100 页），确认是否超线性；
2. 检查 `quirewise-pdf` 文本提取的字体缓存生命周期（是否每页重建）；
3. 若确认为逐页重复解析，考虑在文档级缓存字体/资源；
4. 修复后把 `big.pdf` 的 `read_text` 纳入基线对比。

## 5. 结论

基线已建立：除**大文档文本提取**外，其余路径在数十至数百毫秒量级。
下一轮优先定位 `read_text` 的 23 s 热点。

## 6. 热点定位（第 126 轮）

### 6.1 分页扩展性

`big.pdf`（80 页）按页范围计时（3 次中位数）：

| 页数 | 耗时 (ms) | 每页 (ms) |
|---|---|---|
| 1 | 308 | 308 |
| 10 | 2,186 | 219 |
| 20 | 4,378 | 219 |
| 40 | 9,203 | 230 |
| 80 | 22,838 | 285 |

基本线性（约 220–285 ms/页），不是 O(n²)；问题在于**每页固定成本过高**。

### 6.2 IR 组成

`read --json --pages 1-1` 的单页统计：

```
blocks: 2745
  image: 2250   (每块是 5–10 px 的 PNG，base64 内嵌)
  text : 495
```

即：文本提取路径把每个字符**光栅化为小 PNG** 放进 IR（`pdf_text.c` 的
glyph → PNG 回退），每页 ~2.2k 次 PNG 编码 + base64；80 页约 **18 万个**
PNG。这解释了 220 ms/页 的开销。

### 6.3 为什么会出现 glyph 图像

生成的 PDF 使用内置字体，提取时缺少可用的字符宽度/Unicode 映射，于是
按字符渲染成 6×8 左右的小图占位。文本块与图像块同时存在，说明部分内容
走了文本路径，部分走了回退路径。

### 6.4 优化方向（下一轮）

1. **按输出目标裁剪**：`--text` 不需要图像块；在 provider/IR 构建阶段提供
   “跳过 glyph 光栅化”的正式选项（不是环境变量），由 CLI `--text` 启用；
2. **惰性编码**：图像块仅在序列化 JSON 需要时编码 PNG（`read --text` 直接跳过）；
3. **字体映射**：让内置字体提供 ToUnicode/宽度，使字符走文本路径而不是图像；
4. 修复后复测：期望 `big.pdf` 的 `read --text` 从 23 s 降到秒级以下。

## 7. 结论（更新）

`read --text` 的 23 s 已定位为**逐字符 glyph 光栅化 + PNG 编码**，与页数
线性相关（~220 ms/页）。下一步用“按输出目标裁剪 + 惰性编码”把文本路径
的图像块开销去掉，并保留 JSON 路径的完整性。

## 8. 优化结果（第 127 轮）

实现正式的 `text_only` 选项链路：

```
QwReadOptions.text_only
  → pdf provider: qw_pdf_extract_text_ex(..., QW_PDF_TEXT_SKIP_GLYPH_IMAGES)
  → 跳过 Type3 / TrueType / CFF 字形的光栅化
```

| 指标 | 优化前 | 优化后 |
|---|---|---|
| 80 页提取（pdf 层） | 7,001 ms，180,000 图像块 | **369 ms，0 图像块** |
| CLI `read --text` | 23,224 ms | **9,213 ms** |
| CLI `read --json`（保持完整） | — | 37,327 ms / 120 MB |

`read --text` 仍剩 ~9 s，说明剩余开销在 IR 构建 / txt 写出 / 启动之外的
中间层；下一轮继续拆分 CLI 侧阶段。

## 9. 下一步

1. 给 CLI `read --text` 加阶段计时（provider 返回后到写出完成）；
2. 若 IR 构建占主导，评估 text 路径直接使用 pdf 层 runs（绕过 IR 图像块）；
3. 保持 `--json` 的完整语义不变。

## 10. 阶段拆分（第 128 轮）

用 core API 探针（注册 PDF provider 后）测量 `big.pdf`：

| 阶段 | 耗时 |
|---|---|
| pdf 层逐页提取（`extract_text_ex`，skip glyph） | 369 ms |
| `qw_read`（provider → IR 文档构建） | **465 ms** |
| CLI 总计 `read --text` | 9,213 ms |
| 推导：txt 写出阶段 | **≈ 8.7 s** |

即：解析与提取已不再是瓶颈（合计 <1 s），剩余时间几乎全部在
**IR → txt 写出**（`qw_write(document, "txt", ...)`）。

探针里 `qw_write` 因未设置合适的 view 而返回 `UNSUPPORTED`，但 CLI 同一路径
成功；差值足以说明写阶段占主导。

## 11. 下一步（第 129 轮）

1. 在 txt writer 内加阶段计时（遍历 blocks / 拼接 / 编码）；
2. 检查是否对每个 block 做了重复的 bbox/坐标格式化或临时分配；
3. 若文本层已足够，考虑 txt 路径直接流式写出，避免构建完整 IR 文本视图；
4. 目标：`read --text` 从 9.2 s 降到 1 s 量级。

## 12. 写阶段实测与发现（第 129 轮）

在 CLI 内加计时（CPU 时间）后：

| 阶段 | CPU 时间 |
|---|---|
| `qw_read`（含 80 页提取与 IR 构建） | 0.47 s |
| `qw_write("txt")` | **0.008 s** |
| CLI 总挂钟时间 | **≈ 7.8–8.4 s** |

写阶段 CPU 只有 8 ms，但挂钟仍有 ~8 s，说明耗时不在解析/扩展/写出计算，
而在**等待型 I/O**（最可能是输出 sink 的逐次写入/刷新，或输入读取的
系统调用开销）。

本轮尝试但**回退**的两个实验：

1. txt writer 直接消费 Fixed 视图（绕过 Fixed→Flow 投影）：写出降到 6 ms，
   但 CLI 挂钟不变，且换行粒度变粗（每个 run 一行），已回退；
2. `qw_read` 对 seekable 源也一次性缓冲（保留，core 0.11.0）：行为更一致，
   但未改变挂钟。

结论：下一步必须在 **wall-clock 层面**（而不是 `clock()`）给
`qw_cli_open_source` / sink 写入 / `qw_cli_finish_sink` 加计时，定位
~8 s 的系统调用/等待来源。

## 13. 下一步（第 130 轮）

1. 用 `QueryPerformanceCounter` 或 `GetTickCount64` 给 CLI 的
   open_source / read / write / finish_sink 打点；
2. 检查 `qw_sink_file` 是否对每次 write 直接调用 `WriteFile`（无缓冲）；
3. 若确认，给文件 sink 加用户态缓冲（如 64 KiB），一次性刷盘；
4. 复测并更新本文件。

## 14. 第 130 轮：排除内存/文件源与 sink 后的剩余疑点

实验（同一 `big.pdf`，80 页）：

| 路径 | 结果 |
|---|---|
| 探针：内存源 `qw_read` | 0.49 s |
| 探针：`qw_source_file` + `qw_read` | **0.48 s**（open 0.0 s） |
| CLI `--text` 输出到文件 | ~8.0 s |
| CLI `--text` 输出到 stdout | ~8.0 s |
| CLI `--pages 1-1` | 0.12 s |
| CLI 内部 `clock()` 打点 | read 0.47 s、write 0.008 s |

结论：

1. **输入源与 sink 都不是原因**（文件源探针同样 0.48 s，stdout 也一样慢）；
2. CLI 内部 CPU 时间只有 0.48 s，但挂钟 ~8 s，且随页数线性增长
   （~100 ms/页）；
3. 说明每页存在**不在 CPU 计时内的等待**，且只在 CLI 进程里出现，
   探针同路径没有。

下一步必须用**挂钟高精度计时**（Windows `QueryPerformanceCounter`，
或在 CLI 里 `GetTickCount64`）分页打点，并对比 CLI 与探针在
report/metrics、警告收集、sink flush 上的差异；也需要确认
`clock()` 在 MinGW 下是否只统计了部分线程/用户态时间。

> 注意：本轮未能定位到具体等待点，暂不提交行为改动；core 0.11.0
> （统一缓冲输入）保留。

## 15. 第 131 轮：定位到 `qw_document_free()`（arena 释放）

在 CLI 里加清理阶段打点后：

```
TIMING before cleanup t=0.570
TIMING after report   t=0.570     # qw_report_destroy 很快
TIMING after cleanup  t=7.930     # qw_document_free
```

即：**~7.4 s 花在 `qw_document_free()`**，与 report、sink、输入源均无关。

`qw_document_free()` 只做 `qw_arena_destroy(document->arena)`；说明该文档的
arena 里存在**大量小块**（逐块 `free` 耗时线性于块数）。文本提取路径在
`text_only` 下虽然跳过了字形 PNG，但仍可能为每个字符/块分配临时对象。

对照：探针进程总耗时 ~16 s（内存源 + 文件源两遍），此前只测了
read/write 两段，未把释放计入。

## 16. 下一步（第 132 轮）

1. 在 arena 销毁前打印 `block` 数量与 `bytes`（arena 统计）；
2. 检查 pdf provider 在 `text_only` 下每页的临时分配（UTF-8、宽度、路径）；
3. 优化方向：
   - 增大 provider 的 arena block_size；
   - 复用临时缓冲（按页重置的小 arena）；
   - 或让 IR 直接引用源页码/偏移，减少逐块字符串复制；
4. 目标：`read --text` 从 ~8 s 降到 1 s 以内。

## 17. 第 132 轮：arena 膨胀来源与 reserve API

arena 统计（单页 `--pages 1-1`）：

```
ARENA blocks=6    bytes=450576
ARENA blocks=1091 bytes=78688896   # IR 文档 arena，78.7 MB/页
```

大块分配（≥32 KiB）：**1078 次 / 54.9 MB**（约 2×512+54），与
“块向量从 8 开始反复翻倍”的序列一致：`QwFixedBlockBox` 约 6 KiB，
每次翻倍都在 arena 里留下一份旧数组，最终 ~50 MB/页 → 80 页 5 GB，
销毁时逐块 free 需要 ~7 s。

本轮改动：

- core 新增 `qw_fixed_page_reserve_blocks(page, count)`，一次性预留块数组；
- pdf provider 在 `add_fixed_page` 后用 `text.run_count` 预留。

但实测 `read --text` 仍 ~8.8 s，说明**还有第二条膨胀路径**（尚未定位）。
下一轮需要把 arena 统计临时接到环境变量（不常驻），对比 reserve 前后的
`blocks/bytes/big`，找出剩余分配来源。

## 18. 第 133 轮：reserve 生效但 arena 仍膨胀

开启 `QW_ARENA_STATS=1` 后（单页）：

```
RESERVE page=0 count=495 capacity=0
ARENA blocks=1089 bytes=78547568 big=1076 bigbytes=54794184 huge=2
```

- reserve 确实把块容量从 0 提升到一次预留（否则会是 0→8→16… 的序列）；
- 但 arena 仍是 **78.5 MB/页**、**1076 次 ≥32 KiB 分配**；
- 说明大块分配来自**另一条逐项分配的路径**，不是页面块向量（约 2×538，
  形状像“每项 ~6.4 KiB 的向量反复翻倍”）。

下一轮需要**按分配点归因**：在 `qw_arena_alloc` 里临时记录大分配的
调用者（`__builtin_return_address(0)`），或用 `QW_ARENA_TRACE=1` 打印
前 N 个 ≥32 KiB 分配的尺寸，定位是哪个向量/结构体。

## 19. 下一步（第 134 轮）

1. 加 `QW_ARENA_TRACE`（按尺寸打印，带 return address，符号化后定位）；
2. 找到逐项大分配的结构体后，评估：
   - 结构体拆分（大块指针化）；
   - 或在构建入口一次性 reserve；
3. 目标仍是 `read --text` ≤1 s。

## 20. 第 134 轮：分配点归因

用 `QW_ARENA_TRACE=1` 打印 ≥32 KiB 分配的 `caller - image_base`，再用
`nm -n` 映射符号：

```
ARENA_TRACE size=44154 off=0x783cf
→ qw_pdf_stream_decode_impl + 0x915
```

即：**每页约 1000 次重复调用 `qw_pdf_stream_decode_impl`，每次分配
44,154 字节**（正好是某个流的解码长度），合计 ~44 MB/页，与 arena
~78 MB/页 的规模吻合。

同时 `GROW` 轨迹显示块向量 reserve 已生效（`item=296 needed=495`），
其余 `item=120 needed=1 capacity=0` 是每块首次 push 的小分配，不是问题。

### 结论

瓶颈是**同一个 44 KB 流被反复解码**（很可能随字符/字宽查找触发），
属于缺少文档级缓存，而不是块向量膨胀。

## 21. 下一步（第 135 轮）

1. 在 `qw_pdf_stream_decode_impl` 或其上层的字体/CMap 查找处加
   “同 document + 同流对象”缓存；
2. 确认重复调用的调用者（`qw_pdf_load_font` / ToUnicode / 宽度表）；
3. 修复后复测：期望 44 MB/页 → 几十 KB/页，`read --text` ≤1 s。

## 22. 第 135 轮：再归因到 `qw_pdf_append_content`

在 `qw_pdf_stream_decode` 包装层打印 caller 偏移并符号化：

```
DECWRAP caller=0x78b8c  stream=...
→ qw_pdf_append_content + 0xaa
```

即真正重复调用的是 **`qw_pdf_append_content`**（页面内容/Form 内容拼接），
每页约 1000 次、每次解码一个 44 KB 流。`qw_pdf_append_content` 只在
**页面加载路径**调用（3 个调用点），因此猜测是页面/资源的加载在某处
被反复触发（每 run ~2 次），而不是 ToUnicode。

本轮同时加了 **ToUnicode CMap 文档级缓存**（`pdf_encoding.c`），但实测
`read --text` 仍 ~8.8 s，说明主因是内容流重复解码，不是 ToUnicode。

## 23. 下一步（第 136 轮）

1. 给 `qw_pdf_append_content` 的三个调用点各加调用计数/调用者偏移，
   找出“每页 ~1000 次”的上游（很可能在 `qw_pdf_page()` 或资源解析中
   每次调用都重新 load 页面）；
2. 页面/内容解码结果应在 `QwPdfDocument` 上缓存（类似 `stream_decoded`
   标记），避免重复 inflate；
3. 修复后复测并更新本文件。

## 24. 第 136 轮：根因与结果（8.8 s → ~0.5–1.0 s）

逐层归因链：

```
arena 44 KB 分配 ×~1000/页
→ qw_pdf_stream_decode_impl（无关，仅 80 次）
→ 按尺寸过滤：44156 字节 ×990，调用者 = qw_pdf_read_literal + 0x45
```

根因：`qw_pdf_read_literal()` 对**每个字符串字面量**都分配
`lexer->size + 1`（整个内容流长度），而一页有 ~500 个字符串 token
（文本 run 的各段），于是每页 ≈ 990 × 44 KB ≈ 43 MB，80 页 ≈ 3.5 GB，
销毁时逐块 free → 7 s。

修复：先**扫描定界**字符串（考虑转义/嵌套），按字面量长度分配，再解码。
解码语义不变（转义、八进制、续行、嵌套括号）。

实测 `read --text big.pdf`：

| 版本 | 挂钟 |
|---|---|
| 修复前 | 8.8 s |
| 修复后 | **0.54 s / 1.03 s**（两次测量） |

输出 `big.txt` 仍为 225,679 字节，内容一致。

### 结论

`read --text` 达到秒级以内目标（≤1 s 量级），且 `qw_document_free` 恢复为
毫秒级。该修复同时消除了解析大页面时的二次方内存增长。

## 25. 下一步

1. 把 `read --text big.pdf` 加入基线回归（`bench.py` 已可复现）；
2. 观察 `read --json`（完整语义，含 120 MB 输出）是否仍符合预期；
3. 继续关注 render/raster 路径是否有类似“按整页分配”的字面量问题。

## 26. 第 137 轮：修复后的基线与回归保护

`big.pdf`（80 页，3.5 MB）修复后实测（3 次中位数）：

| 路径 | 修复前 | 修复后 |
|---|---|---|
| read --metadata | 75.8 ms | **96.4 ms** |
| read --text | 23,224 ms | **452 ms** |
| read --json（完整 IR，含 glyph 图像） | 37,327 ms | **14,320 ms**（120.5 MB） |
| render 显示列表 | 207.8 ms | **59.2 ms** |
| 首页光栅化 | 67.9 ms | **74.3 ms** |

说明：

- `read --text` 提升约 **51×**；
- `read --json` 仍输出 120 MB（包含逐字符 glyph 图像，属于完整 IR 语义），
  提升来自字面量分配修复；
- render/raster 同路径受益。

### 回归保护

新增 CLI 测试 `cli_text_scale.py`（`quirewise_cli_text_scale`）：

- 生成 600 段文本 → 转 PDF → `read --text`；
- 断言首尾段落都在输出中，且耗时 **< 15 s**（当前 ~0.6 s）；
- 二次方回归会直接超时失败。

## 27. 下一步

1. 考虑 `read --json` 的按需图像（已有 `text_only`，可扩展到 JSON 的
   “无图模式”）；
2. 复查渲染路径的类似“整页分配”模式；
3. 把本表作为后续基线（每次发布前复跑）。

## 28. 第 138 轮：`--no-glyph-images`（JSON 的无图模式）

新增 CLI 选项 `--no-glyph-images`，通过 `QwReadOptions.skip_glyph_images`
传给 PDF provider，在**任意输出模式**下跳过字形光栅化：

| 命令（big.pdf） | 耗时 | 输出大小 |
|---|---|---|
| `read --json` | 12,846 ms | 120.5 MB |
| `read --json --no-glyph-images` | **1,270 ms** | **19.1 MB** |
| `read --text` | ~450 ms | 0.2 MB |

文本/结构化内容完全保留，只去掉光栅化的字形回退图像。

`cli_text_scale` 同时覆盖该路径：JSON 中不得出现 image 块、大小 <8 MB。

## 29. 下一步

1. 评估把 `--no-glyph-images` 作为 `read --json` 的默认（需兼容性决策）；
2. 复查 render/raster 是否有同类可按需关闭的光栅回退；
3. 发布前用本表 + 规模测试作为固定闸门。

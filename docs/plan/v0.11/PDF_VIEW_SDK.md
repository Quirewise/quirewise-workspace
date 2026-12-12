# PDF 应用层需求分析（R1–R17）

> 输入：PDF 应用层给出的 17 项库需求（R1–R17），全部标为“库”。
> 结论先行：**这是一份“可嵌入 PDF 渲染 SDK”的接口规格，不是现有转换器的扩展清单。**
> 其中 10 项能在现有解析/提取层上以接口和契约工作完成；7 项（R2/R3/R13/R14/R16，
> 以及 R4 的字体描述部分）要求我们新建 PDF 渲染内核。二者的工程量相差一个数量级。

## 1. 需求本质

R1–R17 组合起来等价于 PDFium / MuPDF 的对外 API：

| 组 | 需求 | 本质 |
|---|---|---|
| 页面与句柄 | R1、R8、R9 | 文档/页面句柄生命周期、线程契约、预算 |
| 像素输出 | R2、R16 | 页面栅格化（含 alpha） |
| 矢量输出 | R3 | 内容流解释器 → 显示列表（路径、填充、描边、文字、图像、裁剪） |
| 资源访问 | R4 | 原始 blob（PNG/JPEG）+ 字体描述 |
| 文本层 | R5 | 字符级 quad、line_id |
| 文档结构 | R6、R17 | outline、link、named dest、页标签、viewer prefs、viewport+TRUNCATED |
| 安全 | R7 | LOCKED / WRONG_PASSWORD / unlock 三态 |
| 交付与契约 | R10、R11、R12、R15 | 预编译矩阵、二进制传输、错误码表、语料+golden |
| 渲染增强 | R13、R14 | 表单/注释外观流、透明组/soft mask/blend |

R3 被标为“主路径”、R2 为“回退路径”，意味着应用层要求我们**先给出矢量显示列表**，
位图只是兜底。这直接决定工作量：没有内容流解释器，R3 无从谈起。

## 2. 现状对照（以当前代码为准）

| 需求 | 现状 | 证据/缺口 |
|---|---|---|
| R1 页面句柄/page_info | **部分** | IR 已有 `QwFixedPage{index,width,height,rotation}`；但没有句柄对象、没有惰性加载、page_info 字段不全（MediaBox/CropBox/rotate/用户单位） |
| R2 RGBA8 区域位图 | **部分（v1）** | 没有页面栅格化器。现有“图像”只是把 PDF 内嵌图片解出并转成 PNG（`pdf_text.c` 的 `run->image_data = png`），`quirewise-pdf-raster` v1：路径填充、矩形裁剪、轴向渐变、CropBox 缩放与像素预算；
文本/图像/描边/径向/网格暂跳过（计数）。 |
| R3 矢量显示列表 | **缺失** | 没有内容流解释器：不解析 `q/Q/cm/re/m/l/c/f/S/W/n/Do/BI` 等绘制算子。`pdf_compose.c` 只做对象级 merge/split |
| R4 blob + 字体描述 | **部分** | `QwImage.data` 有内嵌字节，但统一重编码为 PNG；没有按页/按资源的 blob 句柄 API；字体有解析与子集化（`pdf_font.c`/`pdf_cff*.c`/`pdf_glyph.c`），但没有对外的字体描述结构 |
| R5 文本层（line_id/quad） | **部分** | `QwRun{text, bbox, style, confidence}`，bbox 是行级近似；**没有字符 quad，没有 line_id** |
| R6 outline/link/元数据 | **完成（v1）** | 元数据（title/author/subject…）已有映射；outline/link/named dest 已解析（qw_pdf_view_outline / page_links）；
页标签（/PageLabels）与 viewer prefs 已解析。 |
| R7 加密三态 | **部分** | 解密已实现（`pdf_crypt.c`：V5/R5/R6、AES/RC4、用户/所有者口令），provider 会把 `options->password` 传下去；但对外只有 `QW_STATUS_ERR_SECURITY` 一种错误，没有 LOCKED/WRONG_PASSWORD/unlock 状态机 |
| R8 线程与生命周期 | **部分** | 已有契约：arena 非线程安全、文档构建后只读可多线程读；但没有句柄级创建/销毁/引用计数契约 |
| R9 handle 级预算 | **部分** | `QwLimits{max_bytes,max_pages,max_blocks,max_depth,max_inflate_ratio,max_memory}` 是文档级；没有 per-handle 预算 |
| R10 预编译矩阵 | **部分** | 发布只有 win-x64（native/full，含 C SDK/wheel/Zig）；没有 iOS/macOS/Linux/Android/arm64 的预编译 SDK |
| R11 二进制传输 | **基本具备** | C API 直接给指针/长度，天然二进制；新接口必须坚持这一点，禁止走 JSON/base64 |
| R12 错误码映射 | **具备基础** | `QwStatus` + `QwError{code,message,location,remediation}` 已是统一分类；缺一份面向应用层的映射表（库码 → 应用动作） |
| R13 表单/注释渲染 | **缺失** | 只承诺“有 /AP 外观流就渲染”，但我们连注释解析都没有；merge 明确丢弃 AcroForm/annotations |
| R14 透明组/soft mask/blend | **缺失** | 无 PDF 合成模型；图像解码里的 alpha/blend 与页面合成无关 |
| R15 语料+golden | **部分（渲染 + 像素 v1）** | 323/324 conformance、16,238 checks、外部 oracle；但渲染 golden 已有（19 夹具）；光栅器新增结构性像素 golden（4 夹具：
尺寸/非背景数/包围盒/平均色，带跨平台容差）。 |
| R16 低 DPI 缩略图 | **缺失** | 依赖 R2 |
| R17 viewport 限定 + TRUNCATED | **缺失** | 依赖内容流解释器与栅格化（视口裁剪、超预算截断语义） |

> 2026-12-11 复核：上表为立项时的初始状态；当前完成度见 R_CHECKLIST.md
> （R1–R9、R11–R17 完成，R10 部分）。
>
> 第 102 轮：R8 引用计数落地——qw_pdf_view_retain / qw_pdf_view_release，
> close 等价 release；非原子计数，需单线程 release。
>
> 第 103 轮：R10 扩展——release 工作流新增 linux-x64 job（Zig 交叉编译 +
> CLI 冒烟 + verify_release），并修复 POSIX 共享库符号导出（QWC_API
> visibility）、zip 可执行位与校验解压权限；windows/linux 两个 job 均通过。
>
> 第 104 轮：R10 再扩展——macos-arm64 job（构建 + CLI 冒烟 + 校验）；
> 修复 macOS 静态库合并（改用 xcrun libtool -static）。windows、
> linux、macos 三个 job 同时通过。
>
> 第 105 轮：ICC mAB A 曲线——支持输入曲线（16 位表）、B 曲线可选、
> 修正 CLUT 精度字节偏移；新增 A 曲线夹具证明确实走 ICC 路径（白色角
> 变绿、A 曲线反相）。像素 golden 58 个、render golden 50 个。
>
> 第 106 轮：ICC M 曲线——mAB/mBA 在 CLUT 之后按输出通道应用 M 表
> （16 位/8 位），再走 B 曲线与 PCS；新增 M 曲线夹具（绿角变品红）。
> 像素 golden 59 个、render golden 51 个。
>
> 第 110 轮：JPX 4 通道 CMYK 定性——解码器的颜色模型仅支持 Y8 /
> RGB24 / RGBA32；`jp2_parser.c` 的组件模型只接受 3 分量或带 alpha
> （类型 1/2）的 4 分量。通用 4 分量（CMYK）在任何像素解码之前即被
> 拒绝，因此不是探针或色变换缺陷。同时补上公开头文件声明但从未定义
> 的 `qwjp2_decode_status()`（此前调用者会链接失败），并在 alpha 测试
> 中覆盖成功/截断/NULL 三种输入。
>
> 第 112 轮：修复 `page_char_quads` 崩溃——根因是 pdf 提取器的
> `font_cache` 指向临时 arena 中的字体对象，arena 销毁后再次提取即
> 使用已释放内存。新增 `qw_pdf_clear_font_cache()`，view 在销毁快照
> arena 前清空缓存；补“两次 page_text + quads after text”回归测试。
>
> 第 113 轮：JPX 4 分量无 alpha（CMYK 形态）在组件模型处以
> `QW_STATUS_ERR_UNSUPPORTED` 明确拒绝（此前是 INVALID_ARGUMENT）；
> 文本层示例补回 `page_char_quads` 断言（角点有限、bbox 有序、非空），
> 即第 112 轮修复后的端到端验证。
>
> 第 114 轮：ICC RGB mAB——3 输入 lut16Type 完整管线（A 曲线、3D CLUT、
> M 曲线、可选 3×3 矩阵、B 曲线），矩阵在 M 之后、B 之前应用；新增
> `image-icc-rgb-mab` 夹具验证矩阵旋转。像素 golden 60 个、render
> golden 52 个。
>
> 第 115 轮：mBA A 曲线——lut8Type 的 8 位输入表在 CLUT 之前应用，
> 与 mAB 对称；新增 `image-icc-mba-acurve` 夹具（CMYK 0/255 角互换）。
> ICC 路径至此覆盖 mft2/mft1/mAB/mBA 的 A/M/B 曲线与 RGB/CMYK 矩阵。
> 像素 golden 61 个、render golden 53 个。
>
> 第 116 轮：linux-arm64——本地 Zig `aarch64-linux-gnu` 交叉构建并校验
> ELF/AArch64 头；随后新增 `linux-arm64` CI job（ubuntu-24.04-arm 原生），
> 构建 + 冒烟 + verify_release 通过。修复 platform_tag 架构归一化与 wheel
> 平台 arm64 映射（manylinux_2_28_aarch64），四平台矩阵完整。
>
> 第 117 轮：版本推进 0.11.0——本地 native/full 构建与 verify_release 通过，
> 四平台 CI 全部成功；验收文档第 12 节记录。
>
> 第 118 轮：JP2 CMYK 回归闭环——手写最小 codestream（SIZ 4 分量无 alpha
> + COD/QCD/SOT），`qwjp2_decode` 与 `qwjp2_decode_status` 均返回
> `UNSUPPORTED`，作为夹具锁定该错误码。
>
> 第 119 轮：健壮性——view 新增确定性变异 fuzz 冒烟（3 个种子 × 80 次，
> 截断 + 位翻转），驱动 open/page_info/page_text/char_quads/images/
> annotations；全部返回且可释放，无崩溃。
>
> 第 122 轮：修复 fuzz 发现的堆损坏——变异使 `/Height` 膨胀为 10，
> payload 仅 8 字节，ICC 原地转换越界写。现在 ICC 转换要求
> `pixels*components <= payload_size`，未编码图像样本量不符时跳过；
> 新增单字节回归夹具 `image-icc-size-mismatch.pdf`。
>
> 第 123 轮：raster fuzz 冒烟重新接入 CI（3 夹具 × 60 次变异，全部通过），
> 解析 → 图像提取 → 光栅化的稳定性闸门补齐。
>
> 第 124 轮：版本推进 0.12.0——本地 native/full 构建与 verify_release
> 通过，四平台 CI（win-x64 / linux-x64 / linux-arm64 / macos-arm64）
> 全部成功；验收文档第 13 节记录，包含健壮性修复与两套 fuzz。
>
> 第 126 轮：性能热点定位——`read --text` 23 s 源于逐字符 glyph
> 光栅化为 PNG（80 页约 18 万个块，单页 2250 图像 / 495 文本），
> 耗时线性（~220 ms/页）。下一步按输出目标裁剪图像块。
>
> 第 127 轮：正式 `text_only` 选项——`QwReadOptions.text_only` →
> `qw_pdf_extract_text_ex(SKIP_GLYPH_IMAGES)`，跳过 Type3/TTF/CFF 字形
> 光栅化。80 页提取 7.0 s → 0.37 s；CLI `read --text` 23.2 s → 9.2 s。
>
> 第 128 轮：阶段拆分——提取 0.37 s、`qw_read` 0.47 s，剩余 ≈8.7 s
> 集中在 IR→txt 写出；下一轮针对 txt writer。
>
> 第 129 轮：写阶段 CPU 仅 8 ms，挂钟仍 ~8 s——瓶颈在等待型 I/O
> （文件 sink 的逐次写入或输入读取开销）；`qw_read` 改为统一缓冲
> 输入（core 0.11.0）。下一轮用挂钟打点定位。
>
> 第 130 轮：排除源与 sink——文件源探针 0.48 s、stdout 同样 8 s；
> CLI CPU 0.48 s vs 挂钟 8 s，等待随页数线性（~100 ms/页）且仅 CLI
> 出现。下一步用挂钟高精度计时分页打点。
>
> 第 131 轮：定位到 `qw_document_free()`——~7.4 s 花在 arena 销毁
> （大量小块逐块 free），与 report/sink/输入源无关；下一轮从
> arena 统计与临时分配入手。
>
> 第 132 轮：定位到块向量翻倍导致 IR arena ~50 MB/页（80 页 5 GB），
> 新增 `qw_fixed_page_reserve_blocks()` 并在 provider 预留；但挂钟仍
> ~8.8 s，说明还有第二条膨胀路径，下一轮继续统计。
>
> 第 133 轮：`QW_ARENA_STATS` 确认 reserve 生效，但 arena 仍 78 MB/页、
> 1076 次 ≥32 KiB 分配来自另一条逐项分配路径；下一轮用
> `QW_ARENA_TRACE` 归因到具体结构体。
>
> 第 134 轮：归因成功——每页 ~1000 次 `qw_pdf_stream_decode_impl`，
> 每次 44 KB（同一流重复解码），形成 ~44 MB/页 arena；下一步加
> 文档级流/字体缓存。
>
> 第 135 轮：再归因到 `qw_pdf_append_content`（每页 ~1000 次、每次
> 解码 44 KB 内容流）；新增 ToUnicode CMap 文档缓存但主因是内容
> 流重复解码，下一轮定位加载调用方并缓存。
>
> 第 136 轮：根因是 `qw_pdf_read_literal` 对每个字符串字面量分配整页
> 内容长度（二次方增长）。改为先定界再分配；`read --text` 8.8 s →
> 0.54–1.03 s，输出内容不变。
>
> 第 137 轮：修复后基线（80 页）：read_text 452 ms（51×）、
> read_json 14.3 s/120 MB、render 59 ms、raster 74 ms；新增
> `quirewise_cli_text_scale` 回归（600 段 <15 s，当前 0.6 s）。
>
> 第 138 轮：新增 `--no-glyph-images`（`QwReadOptions.skip_glyph_images`）。
> big.pdf 的 JSON 从 12.8 s/120.5 MB 降到 1.27 s/19.1 MB；规模测试同时
> 断言无 image 块、<8 MB。
>
> 第 142 轮：R10 平台矩阵以 0.13.0 四平台 CI 证据收口；R1–R17 全部完成。
>
> 0.14.0：发布 tag `v0.14.0`，release-build 8 个 CLI 目标 + zig-release
> 四平台全绿；CLI 冒烟显示 `core 0.17.0`，版本修复生效。
>
> 第 140 轮：新增 pdf-render 显示列表模糊测试（3 种子 × 60 变异，
> view 解析 → render 解释 → list 释放），全套测试 144 个通过。
>
> 第 139 轮：发布 0.13.0（四平台 CI 全绿）；修正 core 版本字符串由
> CMake 注入（core 0.17.0），下一版 `--version` 不再显示 core 0.5.0。
>
> 第 143 轮：纯文本 PDF 渲染空白修复（`simple-tounicode.pdf`，三方叠加）：
> ① `pdf_glyph.c` 的 `find_table` 只认 `0x00010000`/`OTTO`，Apple 旧
> TrueType 标记 `true`/`typ1` 的字体整体被判不可用 → gid 恒 0；
> ② cmap 只读 Windows（3,1）/（3,10）与 Unicode（0,*），忽略 Macintosh
> （1,0）format 0 字节表，而该子集字体只有这张表；
> ③ render 仅在“可打印 UTF-8 非空”时才发 TEXT op，字符码 0x01–0x0B 的
> run 被整条丢弃（`text=""` 但字形可画）。修复后 gid 1–11 正确解析、
> 六条 TEXT op 全部发出，光栅得 453 个非背景像素，包围盒
> `58,72–178,86` 与 MuPDF（AA 关，`57,72–178,86`）一致。
> 回归：`pdf_glyph_test` 用合成 sfnt 覆盖 `true`+Mac cmap 与
> Unicode 优先级；`pdf_raster_test` 断言该夹具非空白；像素 golden
> 更新为 `nonbg=453`。版本：pdf 0.16.0、pdf-render 0.42.0、
> pdf-raster 0.57.0。

> 第 144 轮：**三仓合并（0.60.0）**。`quirewise-pdf-view` / `-render` / `-raster`
> 合并为 [`quirewise-pdf-sdk`](https://github.com/Quirewise/quirewise-pdf-sdk)，
> 代码位于 `view/`、`render/`、`raster/` 子目录，三条 git 历史完整导入。
> 依据：三仓同日（2026-12-09）创建，四天内 68/62/61 次提交、59/42/57 个版本，
> 锁步演进；测试夹具 144 个中 62 个是重复副本；仓内只有一个消费者（dist 的
> C API 聚合层），对外也只交付一个 C API / 一个 Python 模块。
> 合并后：一个版本轴（`version.cmake` 的 `QUIREWISE_PDF_SDK_VERSION`）、
> 一次 CI、一个下游 pin；**三套 ABI 不变**（view 33、render 22 / 显示列表 20、
> raster 3），安装仍产出三套 CMake 包（`QuirewisePdfView/Render/Raster`），
> `find_package` 用法不变。`quirewise-pdf` 因消费者与内部 ABI 契约不同保持独立。
> 原三仓已归档并在 README 标注去向；dist 与 LumaLeaf 的 pin 各自从 3 条降为 1 条
> （LumaLeaf 的 14 个 pin → 12 个）。dist 版本推进到 **0.15.0**（0.14.1 产物不变）。

## 3. 两个截然不同的工作包

### 包 A：句柄与契约层（M0–M2 可交付）

目标：不改变渲染能力，先把“应用层能拿到的稳定接口”做出来。

- 新包 `quirewise-pdf-view`（或 `quirewise-pdf-api`）：
  - `QwPdfDoc` / `QwPdfPage` 句柄：create/open/lock/unlock/close，引用计数，错误状态机。
  - `page_info`：MediaBox/CropBox/rotate/width/height/user_unit。
  - 文本层：run + `line_id` + 字符 quad（从现有 glyph 位置推导；CFF/TrueType 宽度已有）。
  - outline/link/named dest/页标签/viewer prefs 解析（`/Outlines`、`/Annots`、`/Names`、`/PageLabels`、`/ViewerPreferences`）。
  - 资源 blob：按页枚举 XObject/Image，返回原始字节（PNG/JPEG 不再强制转码）。
  - 字体描述：`QwFontInfo{name, subtype, embedded, glyph_count, bbox, ascent/descent}`。
  - 句柄级预算：在 `QwPdfDoc` 上挂 `QwLimits`，所有分配走 handle 预算。
  - 错误码映射表：`QwStatus`/`QwError.code` → 应用层动作（重试/提示/拒绝）。
- 依赖方向：`types ← core ← pdf(解析) ← pdf-view`。需要先把 `quirewise-pdf` 的
  parser 内部接口（对象访问、页面树、内容流读取）抽成内部头，供 view 使用；
  这一步顺便把 220 KB 的 `pdf_text.c` 边界划清。
- R15 的 golden 基线：先为**提取型输出**（文本、rect、图像 hash）建 golden，
  渲染 golden 等包 B。

### 包 B：渲染内核（M1–M3，主要工作量）

目标：R2/R3/R13/R14/R16/R17。

建议再拆两个包，保持 DAG：

- `quirewise-pdf-render`：内容流 → 显示列表。
  - 图形状态（CTM、颜色空间、线宽/线帽/线接、裁剪、alpha、blend）。
  - 路径构造与填充/描边（含奇偶/非零、虚线）。
  - 文字：字形定位（现有字体/轮廓是基础）、Type3、嵌入字体。
  - XObject（Form/Image）、Shading、Pattern、Function、ExtGState。
  - 注释外观流（R13 的 v1 承诺）。
  - 输出 `QwPdfDisplayList`（版本化结构，op 数组 + 资源表）。
- `quirewise-raster`：显示列表 → RGBA8。
  - 抗锯齿扫描转换、裁剪、图像采样。
  - 合成：alpha、blend、soft mask、transparency group（R14）。
  - 区域渲染（viewport + TRUNCATED，R17）。
  - 低 DPI 缩略图是同一路径的参数（R16）。
- 依赖：`types ← core ← pdf-parse ← pdf-render ← raster`。
- 字体轮廓渲染可以复用现有 `pdf_glyph.c`/`pdf_cff_glyph.c`，这是我们已经领先
  “只做提取”的转换器的地方。

## 4. 与现有原则的冲突点（必须现在定）

1. **M0 里 R2 是 P0**。R2 需要栅格化器，而栅格化器又依赖内容流解释器。
   如果 M0 必须交付 RGBA 页面，M0 就不可能只是“接口层”——要么 M0 接受
   “仅图片页可渲染”的受限实现，要么把 R2 挪到 M1。**这是第一个需要应用层确认的点。**
2. **R3 是主路径，但显示列表的“稳定格式”是长期 ABI**。一旦外部应用按 op 数组
   消费，后续加 op 必须只增不改；必须在 `pdf-render` 里定义版本化 op 枚举与
   兼容规则（只追加、不复用编号、未知 op 跳过）。
3. **线程契约**：建议“文档只读、句柄非线程安全、每线程一个句柄”，与现有
   arena 契约一致；显示列表与位图结果不可变，可跨线程只读。
4. **二进制传输**：新 API 全部 C 指针 + 长度，禁止任何 JSON/base64 中转；
   若应用层需要跨进程，由应用层自己序列化。
5. **预编译矩阵**：建议先做 win-x64（M0，静态库 + 头文件 + pkg-config/CMake
   config），M1 加 linux-x64/macOS，M2 加 arm64；不做 iOS/Android 直到有真实需求。

## 5. 建议的里程碑（按应用层 M0–M4 对齐）

| 里程碑 | 内容 | 交付物 |
|---|---|---|
| M0 | 包 A 骨架：句柄、page_info、错误映射、预算、线程契约、win-x64 预编译、二进制传输 | `quirewise-pdf-view` + 预编译包；R2 若坚持 P0，只能“图片页直出” |
| M1 | 显示列表 v1（路径/填充/描边/文字/图像/裁剪）、blob+字体描述、outline/link、渲染 golden 起步 | `quirewise-pdf-render`；R3/R4/R6/R15 |
| M2 | 文本层字符 quad/line_id、加密三态、viewport+TRUNCATED 语义、页标签/viewer prefs | R5/R7/R17 |
| M3 | 表单/注释外观流、透明组/soft mask/blend、缩略图 | R13/R14/R16 |
| M4 | 全平台预编译矩阵 + 稳定性/ABI 冻结 | R10 |

## 6. 粗估

以一名熟悉代码的工程师计：

- 包 A（句柄/契约/结构解析/预编译）：**6–8 周**。
- 内容流解释器（显示列表 v1）：**10–14 周**。
- 栅格化 + 合成（RGBA/AA/alpha/blend/soft mask）：**8–12 周**。
- 渲染 golden 语料与回归：**3–4 周**（持续）。
- R13/R14/R16：**6–8 周**。

合计约 **7–10 个月**；其中 M0 可在 4–6 周内给应用层一个可对接的骨架
（但位图能力受限）。

## 7. 我的建议

1. **先做包 A**，它不依赖渲染内核，能立刻让应用层开始对接句柄、page_info、
   文本层、outline/link、加密状态与错误映射；同时把 `quirewise-pdf` 的
   parser 边界抽干净（对后续包 B 也是必需的）。
2. **包 B 先做“单页最小渲染器”原型**：矩形 + 文本 + 一张图像，验证显示列表
   结构与栅格化管线，再决定 R3 的 op 集合与性能目标。不要一上来就追 R14。
3. **R2 的里程碑归属请应用层确认**：M0 只做“图片页直出”，还是把 RGBA 整体
   推到 M1？这决定 M0 的承诺边界。
4. **R15 的 golden 必须从 M1 开始就建**，否则 R14 的“像不像 Adobe”没有判据。
5. **不要把这些能力塞进现有 IR**。IR 是“语义文档”，显示列表是“绘制指令”，
   两者混在一起会同时毁掉转换器与查看器的边界。

## 8. 执行进度

| 里程碑 | 状态 | 说明 |
|---|---|---|
| M0 包 A 骨架 | **基本完成** | quirewise-pdf-view：句柄 open/close、page_count、page_info（MediaBox/CropBox/Rotate/UserUnit、旋转后尺寸）、加密三态与就地 unlock；quirewise-pdf 安装内部解析契约并新增 qw_pdf_open_ex（锁定时只读几何、跳过内容流）。 |
| R5 文本层（M0 部分） | **完成（v1）** | qw_pdf_view_page_text：run + bbox + font/size/color + 启发式 line_id；字符 quad 仍未做。 |
| R4 资源访问 | **完成（M0 范围）** | qw_pdf_view_page_images：枚举 Image XObject，编解码载荷保持原样（先解通用过滤器），无编码器时给原始样本 + 位深/分量数；qw_pdf_view_page_fonts：BaseFont/Subtype/内嵌标志/glyph 数/FontBBox/Ascent/Descent。 |
| R12 错误映射 | **完成** | qw_pdf_view_status_action / qw_pdf_view_error_action：retry / prompt password / repair / reject / fail。 |
| R9 句柄预算 | **完成** | max_bytes 拒绝超限输入；max_memory 约束未归还的快照字节，创建计费、释放归还。 |
| R8 线程契约 | **完成（文档）** | 文档只读、句柄非线程安全、快照创建后可跨线程只读；写入 README。 |
| R10 预编译矩阵（win-x64） | **完成** | C SDK（头文件 + 静态库 + CMake config + pkg-config）、CLI、Python wheel、Zig 包；erify_release.py 实际编译并运行 C consumer、安装 wheel 跑 smoke、zig build test。 |
| 绑定暴露 | **完成（Python/C）** | C API 增 qwc_pdf_*（API revision 2），Python 增 open_pdf()/PdfDocument（page_info/page_text/unlock/context manager）；Zig 头文件同步，Zig 包装待用。 |
| M1 包 B | **进行中** | quirewise-pdf-render v1：内容流 → 版本化显示列表（路径/填充/描边/裁剪/图形状态/颜色/CTM）；op 只追加、编号不复用、未知 op 按 size 跳过。文本/图像/着色/注释是后续追加项。 |
| M2/M3 | 未开始 | 字符 quad/line_id、页标签/viewer prefs、注释外观流、透明组。 |

验证（2026-12-09）：全仓 134/134、native 89/89、conformance 323/324（仅 oracles 缺 expat），
pdf / pdf-view / workspace / dist CI 全绿；win-x64 native 与 full 两套预编译产物的
erify_release.py 均通过（C consumer 真编译真运行、wheel 安装后 smoke、zig build test）。

**M0 到此收口**。下一阶段 M1：按 §7.2 的建议先做“单页最小渲染器原型”——
quirewise-pdf-render 的显示列表 v1（路径/填充/描边/文字/图像/裁剪）与版本化 op
格式；R2 的归属仍需应用层确认。

## 9. 打包修复（2026-12-09）

预编译验证暴露了一批**只在“安装后消费”路径上**才会出现的缺陷，已修复：

- QuirewiseCoreConfig 未 ind_dependency(QuirewiseTypes)；
- QuirewiseTxtConfig 缺 Charset，QuirewisePdfConfig 缺 Deflate/Crypto，QuirewiseEbookConfig 缺 Deflate/Crypto/Charset；
- C SDK 的 consumer 示例仍引用已归档的 QuirewiseBase；
- uild_release.py 的 pkg-config 行未包含 types/pdf-view；
- 
elease.yml / zig-release.yml 的克隆列表仍包含 quirewise-base 且缺新包。

验证结果：native 与 full 两个 flavor 的 erify_release.py 均通过（C SDK consumer 真编译真运行、wheel 安装后 smoke、Zig 测试）。

## 10. M1 起步（2026-12-09）

显示列表已建立提取型 golden 基线：`pdfrenderdump` 输出规范化摘要，
`tests/pdf_render_golden.py` 与 `tests/golden/*.txt` 逐夹具对比（7 个可渲染
夹具；加密夹具仍由单测覆盖）。golden 是**本实现的回归基线**，不是外部 oracle；
R15 的渲染像素基线仍等 R2。


- 新包 quirewise-pdf-render，依赖 quirewise-pdf-view 借出的解码内容流；
- 显示列表 v1 op：MOVE_TO / LINE_TO / CURVE_TO（v、y 归一化）/ CLOSE_PATH /
  RECT / FILL / STROKE / CLIP / END_PATH / SAVE / RESTORE / SET_TRANSFORM /
  SET_FILL_COLOR / SET_STROKE_COLOR / SET_LINE_WIDTH；每条 op 带 kind、size
  与当时 CTM；
- 显示列表 v3：BT/ET 解释器（Tf/Td/TD/Tm/T*/TL/Tj/TJ/'）在内容顺序中发出
  TEXT op 并记录 Tm 矩阵；字面量/十六进制字符串解码（Latin-1 → UTF-8），
  advance 通过 view 包的字体宽度度量（简单字体 /Widths+MissingWidth、Type0
  /W+DW），无法解析时回退半 em；TJ 的数字项按 -n/1000*size 移动文本矩阵；
  IMAGE 在 Do 出现处按内容顺序发出（单位正方形 +
  当时 CTM），载荷保持原始 media type（jpeg/jp2/ccitt/jbig2）；
  Form XObject 递归展开（/Matrix 并入 CTM、状态保存/恢复、深度 16）；
  资源作用域链已建立：页面 → 表单 → 嵌套表单，注释外观亦有自己的作用域，
  文本宽度与图像按当前 scope 解析；
- 阴影：`sh` 产出 `SHADING_AXIAL`（轴向 type 2 + 指数函数），携带端点、
  端色、指数、extend 与 CTM；径向（type 3）产出 `SHADING_RADIAL`（两个圆）；
  FunctionType 3（stitching，线性子函数）与 FunctionType 0（采样，8/16 位）
  展开为多段色带，经 `stops/ramps`
  表暴露；其它着色/函数类型暂不产出 op。
- 网格阴影：type 4/5/6/7（Gouraud / 格点 / Coons / 张量补丁）均解析为顶点/
  三角形，渲染产出
  `MESH_GOURAUD`（kind 40）。
- 内联图像：view 扫描 `BI/ID/EI` 给出载荷与偏移，解释器在 `BI` 处产出 `IMAGE`
  （单位正方形 + CTM）；支持无过滤与 DCTDecode。
- 平铺图案：`scn` 记录 `QwPdfRenderPattern`（bbox/步距/Matrix），图案内容在图案
  空间解释为 op 区间，FILL/STROKE 的 `pattern_index` 指向图案表；消费者重复
  该区间并裁剪到路径。PatternType 1 的 PaintType 1/2 均支持；未着色图案把
  `scn` 颜色写为瓦片区间首个 `SET_FILL_COLOR`。
- 注释：`qw_pdf_view_page_annotations` 暴露 /Annots 与外观流，渲染在页面
  内容之后把 /BBox 映射到 /Rect（状态字典取 /AS 或首项）。
- QwPdfViewRun 现在携带图像占位载荷（ABI 3），渲染包不再二次提取；
- 图像 op 的原始载荷提取（page_images）与字体字宽推进是下一步；
- 测试使用 ill-rect.pdf、ezier-circle.pdf、clip-fill.pdf 与加密夹具
  （锁定文档拒绝渲染）。

## 11. R2 起步（2026-12-09）

新包 `quirewise-pdf-raster`（0.1.0，ABI 1）建立显示列表 → RGBA8 的消费者：

- 路径填充（非零/奇偶）、曲线自适应折线化、矩形裁剪掩码；
- 图形状态 `q/Q`、填充色、线宽；轴向渐变（含 stops）；
- `CropBox` 为页面范围，`options.scale` 缩放，`max_pixels` 预算；
- 文本/图像/描边/径向/网格暂不绘制，`ops_skipped` 如实计数；
- 夹具测试：fill-rect / clip-fill / bezier-circle / shading-axial / 预算 / 加密。

已接入：统一 CMake（PDFRASTER）、C API `qwc_pdf_raster_page`、Python
`PdfDocument.rasterize()`、release 打包与 CI 克隆列表；工作区 full/native
测试各自通过。

像素 golden（R15 v1）：`pdfrasterdump` + `pdf_raster_golden.py`，对
fill-rect / clip-fill / bezier-circle / shading-axial / image-raw 固化结构摘要。
光栅器已支持 8 位原始样本、JPEG（DCT）与 JPEG 2000（JPX）图像（XObject +
内联），以及轴向/径向渐变、Gouraud 网格与描边；文本仍跳过。
同时修正渲染器颜色算子的填充/描边大小写颠倒（lowercase=fill）。
光栅器支持视口矩形（R17）与预算截断标记（R16 缩略图路径）。
R14 部分：`gs` 的 /ca、/CA 进入显示列表（SET_FILL_ALPHA/SET_STROKE_ALPHA）
并在光栅器做常量 alpha 混合；/BM 的可分离与非可分离混合模式均已应用；
soft mask（/SMask）仍未实现。

文本绘制（R2/R6 图像化路径）：
- 第 41 轮：光栅器 `TEXT` 用 `qw_pdf_view_font_program()` 取字体程序，
  `qw_pdf_glyph_gid_for_code()` 做 cmap 映射，`qw_pdf_glyph_outline()` 取
  TrueType 轮廓，二次曲线扁平化后按文本矩阵/CTM 填充（hmtx 步进）；
- 第 42 轮：CFF 文本——ASCII 码 → 字形名 → CFF charset GID → 扁平化
  charstring → 按 FontMatrix 填充；pdf 的 CFF 轮廓契约进入内部头（0.9.4），
  raster 0.11.0。像素 golden 扩到 15 个夹具（含 `text-truetype`、`cff-text`）。
第 43 轮：字宽改取 PDF `/Widths`/Type0 `/W`+`/DW`（view 0.23.0 ABI 20，
`qw_pdf_view_font_advance()`），TrueType 回退 hmtx、CFF 回退 0.5 em。
第 44 轮：Type0/Identity-H 文本——显示列表 TEXT 保留原始字节
（render 0.24.0 ABI 16/list 14），view 0.24.0 提供 is_type0 与 CID→GID，
raster 0.13.0 按 CIDToGIDMap 取字形并以 /W、/DW 步进；像素 golden 16 个。
第 45 轮：soft mask——view 0.25.0 取 /SMask 表单内容与资源作用域，
render 0.25.0 产出 SOFT_MASK_BEGIN/END，raster 0.14.0 把掩码区间渲染到
独立缓冲并按亮度/alpha 缩放后续覆盖；像素 golden 17 个。
第 47 轮：简单字体编码——pdf 0.9.5 暴露 code→Unicode（/Encoding +
/Differences + /ToUnicode），view 0.26.0 提供 `qw_pdf_view_font_unicode`，
raster 0.16.0 在 cmap 查询前先做编码映射；像素 golden 18 个。
第 48 轮：CFF 字形名映射——pdf 0.9.6 提供 Unicode→字形名与
code→字形名（/Differences 优先），view 0.27.0 暴露 glyph name，
raster 0.17.0 的 CFF 文本改按该名查 charset。
第 49 轮：Type0 + CFF——pdf 0.9.7 增加 CFF charset 的 CID→GID，
raster 0.18.0 的 Type0 分支对 CFF 字体按两字节 CID 取扁平化 charstring
并填充；像素 golden 19 个。
第 50 轮：发布面——C API revision 2 的 `qwc_pdf_raster` 接受选项结构
（scale、viewport、allow_truncated、max_pixels、background）并返回
truncated；Python `PdfDocument.rasterize()` 同步暴露 viewport/截断；
`verify_release.py` 在 native 与 full 预编译包中实际断言 viewport=10×10
与 max_pixels 截断，C SDK 的 raster 示例同步通过。
第 52 轮：性能——raster 0.20.0 按页面缓存已解码字体程序（最多 8 个，溢出
复用槽位），400 次文本 run 的 TrueType 页面从约 540 ms 降到约 20 ms（暖
缓存），输出不变；新增重复文本夹具。
第 53 轮：raster 0.21.0 文本掩码按字形包围盒限定——复用整页掩码缓冲，
只清零/扫描/混合包围盒行；A4 页面 400 字形约 17 ms（暖缓存），golden 不变。
第 54 轮：图像色彩空间——view 0.29.0 将 /Indexed（字符串/流调色板、
1/2/4/8 位索引、Gray/RGB/CMYK 基色）展开为 RGB，/ICCBased 按 /N 取分量数；
raster 0.22.0 增加 indexed/CMYK 夹具与 golden（24 个像素夹具）。
第 55 轮：Type3 字体——view 0.30.0 暴露 CharProc 内容流与 FontMatrix，
第 56 轮：文本自包含——view 0.31.0 提供按作用域解析的字体程序与
文本 run（字形 GID + 步进），render 0.28.0 在显示列表中携带字体表与
字形表（ABI 19/list 17），使 form/annotation 内的文本不再依赖页面资源；
raster 切换消费字形表在下一轮完成。
第 57 轮：raster 0.24.0 改为按字体表/字形表绘制文本（删除 code→GID、
Unicode、advance、CFF 名称等页面级查询，文本代码净减约 460 行），
form 内嵌字体文本可正确出字；view 0.31.1 修复 Type0 CFF 的 CID→GID。
像素 golden 26 个。
第 58 轮：注释外观——render 0.29.0 对 form/annotation 按 /BBox 发 RECT+CLIP，
外观流不再越界；新增注释外观夹具（红框 + 内嵌字体文本），raster 0.25.0
加测试与 golden（27 个像素夹具）；render golden 22 个随 CLIP 更新。
第 59 轮：文本渲染模式 Tr——render 0.30.0 在 TEXT 条目携带 mode 与
描边色/线宽（ABI 20/list 18），raster 0.26.0 实现填充、描边、填充+描边、
裁剪文本（逐字形并集掩码后与当前裁剪求交）；新增 text-modes 夹具，
像素 golden 28 个。
第 60 轮：子作用域软掩码——view 0.32.0 新增 soft_mask_in_scope（ABI 28），
render 0.31.0 在应用 gs 的作用域解析 /SMask，form/annotation 内的软掩码
生效；raster 0.27.0 新增 form-softmask 夹具（亮度 0.5 → 50% 混合），
像素 golden 29 个、render golden 23 个。
第 61 轮：ICC 色彩变换——view 0.33.0 对 /ICCBased RGB 图像解析矩阵/TRC
曲线（curv），经 D50 适配矩阵转 sRGB 并做 sRGB 编码；不合规 profile 回退
原始样本。新增 image-icc 夹具（线性 gamma 1.0，sRGB 基色）：
输入 (128,64,32) → 输出 (188,137,99)；另补 form-image 夹具验证子作用域
图像。像素 golden 31 个、render golden 24 个。
第 62 轮：透明组（R14）——view 0.34.0 暴露 form /Group（I/K，ABI 29），
render 0.32.0 发 GROUP_BEGIN/END（ABI 21/list 19），raster 0.29.0 用
离屏 RGBA 缓冲实现隔离组（透明起始）与非隔离组（复制背景），结束
source-over 合成；/K 敲除暂未实现。新增隔离/普通组夹具，两者合成
结果不同；像素 golden 33 个、render golden 26 个。
第 63 轮：/K 敲除——raster 0.30.0 在敲除组中把每个顶层绘制操作（填充、
描边、图像、文本）画到清空图层，再与组背景合成，后画元素覆盖先画元素；
新增 form-group-knockout 夹具（红色元素被后画蓝色擦除，avg 0,0,229 对比
普通组 25,0,229）。像素 golden 34 个、render golden 27 个。
第 64 轮：Type3 的 Tr 3（不可见）——render 0.33.0 跳过 CharProc 但仍推进
步进；新增不可见 Type3 夹具（ops=0、光栅全白）。JP2 alpha 调研：本机
opj_compress 可生成 RGBA JP2，但解码器对 4 分量+MCT 返回 UNSUPPORTED，
留待后续。像素 golden 35 个、render golden 28 个。
第 65 轮：JP2 alpha 打通——更正 cdef 通道关联后，jp2 0.10.0 在容器声明
alpha 时输出 RGBA32（不再白底合成），types 0.1.1 追加 QW_PAGE_IMAGE_RGBA32，
raster 0.32.0 采样第 4 通道作为覆盖。新增 image-jpx-alpha 夹具（不透明红、
半透明红、不透明黑、半透明黑四象限），jp2 包新增 alpha 单测；
像素 golden 36 个、render golden 29 个。
第 66 轮：R16 缩略图——raster 0.33.0 新增 qw_pdf_raster_thumbnail
（最大边约束、不放大、沿用背景/视口/预算，ABI 3），单测覆盖 10x10 与
大尺寸不放大两种情况。
第 67 轮：R12 错误码映射——types 0.2.0 新增 QwStatusAction 与
qw_status_action()/qw_status_action_name()，逐码映射为 8 类应用动作；
新增 ERROR_MAPPING.md 权威表，status 测试逐项断言映射完整。
第 68 轮：R17 组合场景——新增 combo-scene 夹具（CropBox 160×100、
隔离透明组、亮度软掩码），测试断言 viewport 与整页对应区域逐像素一致、
缩略图保持 16:10、allow_truncated 按预算截断（80×25）；像素 golden 37 个、
render golden 30 个。
第 69 轮：R13 注释子类型——新增 Text/FreeText/Highlight/Ink 外观夹具；
修复 form/annotation 未发 SAVE/RESTORE 导致裁剪与 alpha 泄漏（后续注释
被前一个注释裁剪）的问题，render 0.34.0 在每个外观前后发 SAVE/RESTORE；
raster 0.35.0 断言图标黄色、Multiply 高亮、字形像素与墨迹线条；
第 70 轮：发布层暴露——C API 增加 qwc_pdf_thumbnail（QWC_API_VERSION 3）
与 qwc_status_action/_name；Python 增加 PdfDocument.thumbnail() 与
quirewise.status_action()；C 消费者示例与发布校验脚本加入 thumbnail 断言。
（阈值见 raster 0.35.0 断言）
第 74 轮：发布脚本自动选择 Python——新增 tools/release_python.py，
Windows 优先探测 py -3.13（build/venv/ensurepip 可用），
build_release.py 与 verify_release.py 自动 re-exec；默认 python 调用
即可完成 wheel 构建与全量校验（msys Python venv 问题不再阻塞）。
第 71 轮：完整发布校验——构建 full flavor 发布物（CLI/C SDK/Python wheel/
Zig），verify_release 使用 Python 3.13 全部通过：CLI 63 providers、C SDK
raster+thumbnail、Python wheel（rasterize/thumbnail/status_action 冒烟）、
Zig build test；msys Python 的 venv ensurepip 不可用，需用 py -3.13 执行校验。
第 72 轮：旋转页面——render 0.35.0 将 /Rotate 90/180/270 烘焙进初始 CTM，
raster 0.36.0 按旋转后的范围计算设备尺寸（viewport 同步旋转）；
新增 rotate-content 与 annot-rotate0/90 夹具，断言左上黑块旋转到右上、
注释 /Matrix 在旋转页上保持位置。像素 golden 41 个、render golden 33 个。
第 73 轮：R5 文本层——新增 text-lines 夹具：view 测试断言两条合并文本
run（AB/CD）与每字符 quad run（非退化 bbox），并验证视觉行 line_id
分离；raster/render 增加对应 golden。像素 golden 42 个、render golden 34 个。
第 75 轮：JP2 alpha 与 /SMask 组合——渲染路径（view 解码 + raster 采样）
同时叠加 JP2 alpha 与软掩码；新增 image-jpx-alpha-smask 夹具，
断言不透明/半透明 × 掩码/无掩码四象限。像素 golden 43 个、
render golden 35 个。已知限制：/Decode 与翻转仍只在提取侧生效。
第 76 轮：渲染侧 /Decode 与翻转——view 解析 Decode 数组（ABI 30），
render 在 IMAGE 条目携带 Decode 与 flip_x/flip_y（ABI 22/list 20），
raster 采样时应用逐通道映射与镜像；新增 image-decode-flip 夹具
（红/蓝两像素 + 反转 Decode + 负宽度 CTM），断言左右互换且颜色反转。
像素 golden 44 个、render golden 36 个。
第 77 轮：可选内容组（OCG）——view 0.33.0 提供 oc_visible_in_scope
（/Properties 名称 → /OCProperties /D /OFF/ON，含 OC MD 成员数组），
render 0.38.0 在 BDC/EMC 中抑制默认关闭组的内容输出；新增 ocg-hidden
夹具：关闭图层不绘制，其余内容正常。像素 golden 45 个、render golden 37 个。
第 78 轮：XObject/注释的 /OC 过滤——view 0.34.0 为图像/表单/注释增加
visible（ABI 32，按 /OCProperties /D /OFF），render 0.39.0 跳过不可见
对象；新增 ocg-objects 夹具（隐藏图像 XObject 不绘制，可见图像正常）。
像素 golden 46 个、render golden 38 个。
第 79 轮：R5 字符 quad 公开 API——view 0.35.0 新增
qw_pdf_view_page_char_quads（bbox + line_id，ABI 32）；text-lines
测试断言 4 个 quad、左右顺序、行 id 分离与非退化 bbox。
第 80 轮：OCG 在软掩码组与图案内——验证隐藏 BDC 内容在两种子内容中同样
被抑制；新增 ocg-softmask（掩码全白 → 红色全覆盖）与 ocg-pattern
（瓦片仅红色底）夹具。像素 golden 48 个、render golden 40 个。
第 81 轮：Lab 颜色空间——view 0.36.0 解析 [/Lab 白点 范围]，按
Lab→XYZ→sRGB 转换（白点归一到 D50，中性色保持中性）；新增 image-lab
夹具：L=50 → 119 灰、L=100 → 白。像素 golden 49 个、render golden 41 个。
render dump 同步去掉图像 payload hash（同一字节在不同构建下 hash 不一致，导致 full 构建 golden 误报）；保留 size/尺寸/decode/flip 作为身份。
第 82 轮：ICCBased CMYK——view 0.37.0 解析 A2B0 mft2（4 输入通道、
2 点网格、输入/输出表、16 角 CLUT 插值），CMYK→PCS XYZ→sRGB；
无 A2B0 时保留原 CMYK 公式。新增 image-icc-cmyk 夹具：CMYK 0 → 白、
CMYK 255 → 黑。像素 golden 50 个、render golden 42 个。
第 83 轮：字符 quad 的 source code——view 0.38.0 按 UTF-8 序列与字体宽度
拆分文本 run，填充 QwPdfViewCharQuad.code；text-lines 断言 A/B/C/D。
光栅化文本段落仍作为 code=0 的回退。
第 84 轮：旋转文本 quad——pdf 提取记录基线原点与 text-space 线性部分，
view 0.39.0 的 QwPdfViewCharQuad 增加四角（基线方向 + 上方向，ABI 33）；
text-rotated 夹具断言 A/B 基线竖直、无水平位移。
第 87 轮：旋转行分组调查——发现多行旋转文本（多 Tm 段）在提取侧生成
光栅化图像 run，缺少 text-space 矩阵，无法仅凭 view 层投影区分行；
单行旋转文本仍有布局字段。尝试的投影/bbox 分组在夹具上不稳定，已回退，
保持树绿。后续需在 pdf 提取侧记录每个 run 的 text matrix 后再做行分组。
第 88 轮：旋转行分组落地——view 0.42.0 依据 text-space 矩阵（回退 bbox
长宽）判定文本方向：竖排按 x 中心、横排按 y 中心聚类；text-rotated-lines
夹具的两条平行旋转行获得不同 line_id，原有横排行分组保持不变。
第 89 轮：ICCBased Lab PCS——view 0.43.0 检查 profile PCS 签名 Lab，
A2B0 输出按 L=o0×100、a/b=o×255−128 转 Lab→XYZ→sRGB；XYZ PCS 路径不变。
新增 image-icc-lab 夹具：CMYK 0 转白、CMYK 255 转黑。像素 golden 53 个、
第 90 轮：CalGray——view 0.44.0 解析 /WhitePoint 与 /Gamma，灰度值作为
CIE 亮度 Y，X/Z 按白点色度推导，再归一到 D50 并编码为 sRGB；新增
image-calgray 夹具：gamma 0.5 使 128 提升到约 219。像素 golden 54 个、
第 91 轮：ICC mft1（LUT8）——view 0.45.0 支持 A2B0 的 8 位 CLUT 版本，
沿用 4 维插值与 Lab/XYZ PCS 分支；新增 image-icc-mft1 夹具：白色角转白、
其余转黑。像素 golden 55 个、
第 92 轮：发布流水线修复——release-build 在 Windows/Zig cc 下因 69 个
-D 夹具宏触发“command line too long”；改为生成 pdf_image_fixture_macros.h
（运行时拼接夹具路径），编译命令只保留 QW_PDF_FIXTURE_DIR。
release-build 期间又发现 py -3.13 的 uild 模块不可用：wheel 构建改用
当前（re-exec 后）解释器的 sys.executable，并把能力探测收紧为检查
build.__file__。最终 release-build 在 GitHub Actions 上从构建到
verify_release 全流程成功。
第 93 轮：发布工作流 flavor 输入——release-build 增加 both/native/full
选择，可用 native-only 快速验证（脚本侧仍保持完整构建能力）。
JPX 4 通道 CMYK 需要解码第 4 个分量并新增页面类型，本轮未动。
第 94 轮：JPX 4 通道 CMYK 调研——本机 opj_compress 可用，用
-i raw -F 64,64,4,8,u 可生成真正的 4 分量 JP2；解码侧在分量校验
（used_components/all_components、MCT 的 alpha 索引）处返回
QW_STATUS_ERR_UNSUPPORTED，放宽后仍有其它校验拒绝，未能一次落地。
实验改动已回退，jp2/pdf_image 测试保持通过。下一步需完整梳理 4 分量 + MCT 的解码路径后再修改。
第 95 轮：继续打通 jp2 层——用 opj_compress 生成 4 分量、mct=0、colr=CMYK
（enum 12）的 JP2；补充 CMYK 颜色盒识别与 4 分量校验后，错误从
UNSUPPORTED 前移到 FORMAT（tile-part 校验），说明颜色/分量层已通过，
剩余阻塞在 tile-part/包解析。实验改动已回退，避免未验证解码路径进入主干。
第 96 轮：继续定位——在 jp2 全部 FORMAT 返回点插桩后，错误来自
jp2_codec.c 的 qwjp2_probe 检查；但探针内部 memcmp=0、签名匹配，
仍被判定失败，属于尚未解释的行为（可能与链接/旧符号或构建缓存有关）。
该问题连续 4 轮（93-96）未解决，决定：JPX 4 通道 CMYK 正式列为已知限制，
不在本轮继续消耗；后续若重启，先用干净构建目录与最小复现程序验证探针。
第 97 轮：ICC mAB（lut16Type）——view 0.46.0 解析 A2B0 的 mAB 结构
（B 曲线 + CLUT），Lab/XYZ PCS 分支复用；A/M 曲线或矩阵仍回退。
新增 image-icc-mab 夹具：白角转白、其余转黑。像素 golden 56 个、
render golden 48 个。
第 98 轮：旋转行内排序——view 0.47.0 在每个 line_id 内按基线方向投影
对文本 run 做稳定排序（图像占位 run 保持原槽位）；新增 text-rotated-order
夹具：内容流先 CD(y=40) 后 AB(y=10)，文本层输出 AB、CD。
第 99 轮：文本层文档固化——新增 docs/plan/v0.11/TEXT_LAYER.md，明确
run/char quad 结构、行分组与行内排序不变量、旋转示例、回退规则与限制；
发布工作流增加夜间 schedule（native 构建 + 校验，full 跳过）。
第 100 轮：ICC mBA（lut8Type）——view 0.48.0 解析 mBA 的 B 表（可选
256 项）与 8 位 CLUT，Lab/XYZ PCS 复用；新增 image-icc-mba 夹具：
白角转白、其余转黑。像素 golden 57 个、render golden 49 个。像素 golden 55 个、
render golden 47 个。
第 85 轮：ICCBased 灰度 TRC——view 0.40.0 解析 kTRC（恒等/gamma/采样表），
PCS 亮度经 sRGB 编码；新增 image-icc-gray 夹具：0→黑、128→187、255→白。
像素 golden 51 个、render golden 43 个。
第 86 轮：CalRGB——view 0.41.0 解析 /WhitePoint /Gamma /Matrix，线性化后
经矩阵映射到 XYZ、白点归一到 D50、编码为 sRGB；新增 image-calrgb 夹具：
红保持饱和、中灰 128 → 188。像素 golden 52 个、render golden 44 个。
像素 golden 38 个、render golden 30 个（含 SAVE/RESTORE）。
render 0.27.0 在文本显示时按 FontMatrix×字号×文本矩阵×CTM 内联解释字形，
raster 0.23.0 增加 Type3 夹具（单位方形字形）；像素 golden 25 个。
第 51 轮：图像 /SMask——view 0.28.0 解码 8 位掩码，render 0.26.0 随图像
条目携带掩码，raster 0.19.0 在采样时按掩码缩放覆盖；像素 golden 20 个。
第 46 轮：raster 0.15.0 把掩码纳入 q/Q 图形状态（引用计数恢复），
混合覆盖累积进 alpha 通道，Alpha mask 可用；夹具验证 Q 后不再受掩码影响。

**发布闭环（R2 交付）**：native 与 full win-x64 预编译包经 `verify_release.py`
全量验证通过：CLI、C SDK（含 `quirewise-raster` 示例实际调用
`qw_pdf_raster_page`）、Python wheel（`PdfDocument.rasterize()`）、Zig 包。
过程中修复两处打包缺陷：`quirewise-pdf` 的依赖库未 PUBLIC（纯 PDF 消费者
链接缺 Crypto/Deflate/Charset/图像编解码）与 Python 绑定缺少 `c_ubyte` 导入。

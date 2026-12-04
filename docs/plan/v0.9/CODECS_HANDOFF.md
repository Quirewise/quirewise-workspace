# 三解码器实现交接（2026-12）

## 结论

- **HEIC（HEVC 帧内）**：已完成，可验收。
- **AVIF（AV1 帧内）**：主流样本通过，高级特性待补。
- **JXL（lossless modular）**：地基完成，通道解码未实现。

## HEIC

- 代码路径：`hevc_decoder.c`（SPS/PPS/slice 头）、`hevc_decode.c`（CTU/CU/PU/TU、
  残差、SAO、QP 语义、WPP）、`hevc_cabac.c`、`hevc_contexts.c`、
  `hevc_recon.c`（预测/DCT/DST/反量化/色度）、`image_heic.c`（公共入口）。
- 证据：
  - 熵层：56,703 条 RC 与参考逐条一致；
  - 像素层：`our_y.bin` / `our_c.bin` 与 `ref_nofilt.yuv` 的 Y、Cb、Cr
    **逐字节一致**；
  - 公共入口：1280×854 RGB24，vs ffmpeg 45.82 dB（色度上采样/矩阵取整差异）。
- 关键修复记录见 `CODECS.md` 第 110–181 轮。

## AVIF

- 代码路径：`image_avif.c` + `av1_*.c`（OBU/帧头/tile/预测/变换/环路滤波）。
- 证据：11 个非 palette 样本 diff=0；`clap_cropped.avif` 256×256 解码成功；
  palette 路径显式禁用并优雅失败（无堆损坏）。
- 待补：palette、loop restoration、10/12-bit、segmentation。

## JXL

- 已就绪：
  - `jxl_parser.c`：容器 probe（库内导出 `qwimage_jxl_probe`，4/4 样本识别）；
  - `jxl_decoder.c`：签名/SizeHeader/ImageMetadata/FrameHeader；
  - `jxl_ans.c`：16-bit 小端位读取、alias 表（参照 `InitAliasTable`）、
    32-bit 状态机、16-bit 归一化、HybridUint。
- 已取证（参考 libjxl）：
  - 帧头后 76 bit 处为 `has_tree`；`jxl_lossless.jxl` 与 `jxl16.jxl` 均为 0；
  - `DecodeHistograms` 五步流程（LZ77 → context map → prefix 标志 →
    uint 配置 → ANS 分布）；
  - `DecodeGroup` 无额外树头，直接按通道解码。
- 待实现：`DecodeHistograms`、默认树通道重建、transform（RCT/palette/squeeze）。

## 构建与样本

- 构建：`cmake --build .tmp/build-img`（Ninja + mingw gcc，Release，零警告）。
- 样本/参考：`.tmp/codecs-r1/`（`example.heic`、`ref_nofilt.yuv`、`jxl_lossless.jxl` 等）。
- oracle：`dec265 --disable-deblocking --disable-sao`（libde265）与 ffmpeg。

## 会话末状态（第 236 轮更新）

- 构建：零警告。
- HEIC：Y/Cb/Cr 与 `ref_nofilt.yuv` **逐字节一致**（本轮复验 True/True/True）。
- AVIF：
  - palette 已启用；堆溢出（stride 填充循环）已修复；
  - 语法顺序与参考一致（y 尺寸+颜色在 uv_mode 之前）；
  - `meta_size_zero.avif` 首块颜色/平面与参考一致；
  - 剩余：块 (2,0) 系数解码存在亚比特偏差，导致后续块熵位置漂移
    （约 1.4 bit / 2 个块），需对齐 `txb_skip_ctx` 或逐 txb 位消耗；
- JXL：容器 probe + ANS 核心 + 帧布局/直方图位流取证；通道解码未实现。
- 对照工具（.tmp/codecs-r1）：
  - `aomdec.exe`（插桩：REFSTART/REFPAL/REFYCOL/REFUCOL/REFCACHE/REFTXB）；
  - `dump_obu.exe`（HEIF → AV1 OBU）；
  - `test_avif_dump.exe`（DUMPYUV/AVIFINFO/PALDBG/TXBDBG）；
  - `test_heic_page.exe`（公共入口 RGB）。

## 最终状态（第 243 轮）

- 构建：零警告。
- HEIC：Y/Cb/Cr 与 `ref_nofilt.yuv` 逐字节一致（复验 True/True/True）。
- AVIF：
  - palette 启用、堆溢出修复、语法顺序与参考一致；
  - 边缘块：完整 txb 网格解码 + 平面 padding + 部分可见预测；
  - `meta_size_zero.avif` vs ffmpeg yuv444p：**1084/1089 字节一致**
    （仅右边缘第 32 列 5 个像素差 1–3，预测侧待对齐）；
  - 非 palette 样本保持 diff=0（常规尺寸）。
- JXL：容器 probe + ANS 核心（alias/state/HybridUint）+ 帧布局与
  `DecodeHistograms` 位流取证；通道解码未实现。
- 参考工具：`.tmp/codecs-r1/ref/aom-dec-build/aomdec.exe`（插桩）、
  `dump_obu.exe`、`test_avif_dump.exe`、`test_heic_page.exe`。

## 会话末状态（第 249 轮）

- 构建：零警告。
- HEIC：Y/Cb/Cr 与参考**逐字节一致**；公共入口 RGB24（45.82 dB vs ffmpeg）；
  熵层 56,703 条 RC 与 libde265 逐条一致。
- AVIF：
  - 非 palette 样本 diff=0；palette 启用并修复堆溢出；
  - 语法顺序、颜色缓存、首块颜色均与参考一致；
  - `meta_size_zero.avif`（33×11，YUV444 全范围）1084/1089 字节一致；
  - 剩余 5 像素（第 32 列）源于最后一块 `(0,8)` 的 y_mode 读偏，
    根因是此前某块尾部的亚比特位消耗差（约 3 bit）；
- JXL：容器 probe（库内验证）+ ANS 核心（alias/state/HybridUint）+
  帧布局与 DecodeHistograms 位流取证；通道解码未实现。

## 参考工具链（.tmp/codecs-r1）

- `ref/aom-dec-build/aomdec.exe`（插桩 REFSTART/REFMODE/REFPAL/REFYCOL/
  REFUCOL/REFCACHE/REFTXB/REFCTX）；
- `dump_obu.exe`：HEIF → AV1 OBU（供 aomdec）；
- `test_avif_dump.exe`：DUMPYUV / AVIFINFO / PARTDBG / PALDBG / TXBDBG；
- `test_heic_page.exe`：HEIC 公共入口 RGB 输出。

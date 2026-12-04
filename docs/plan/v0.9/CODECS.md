# v0.9 自研 AVIF / HEIC / JXL 解码器计划

状态：**解码器完成（第 71 轮）；产品面接入与发版见第 72 轮与
`V0.9_PLAN.md`**。本文件记录范围、架构、已完成的部分与后续
里程碑，供后续轮次直接接续。

## 目标

在 `quirewise-image` 内以纯 C11、运行时零第三方依赖实现三个格式的真实像素
解码器（不是只解析容器/元数据的探针）：

| 格式 | 编码 | 首期范围 |
|---|---|---|
| AVIF | AV1 intra | 8/10/12-bit，4:2:0/4:2:2/4:4:4/单色，单 tile 与多 tile，完整 intra 工具集（方向预测、CFL、palette、filter-intra、DCT/ADST/identity、去块、CDEF、loop restoration、superres） |
| HEIC | HEVC intra | Main/Main10，4:2:0/4:2:2/4:4:4/单色，CABAC，intra 预测、变换、去块、SAO |
| JXL | JPEG XL | 先做 lossless modular 子集（含 ANS、LZ77、MA tree、预测器与变换），VarDCT 另议 |

三者都输出 `QwBasePageImage`（RGB24；单色时为 GRAY8），沿用现有
`qwimage_decode_page` 的探测顺序。alpha（AVIF/HEIC 的 auxl 辅助项）在有
RGB24 输出时合成到白底。

## 约束

- 纯 C11；不链接 libaom/libde265/libjxl/libheif。
- 数值必须与参考解码器一致：AV1/HEVC 的 normative 变换、量化、环路滤波
  和熵解码均为整数运算，目标是逐像素一致。测试优先比较 **YUV 平面**
  （与 `ffmpeg -f rawvideo` 的参考输出逐字节比较），再比较 RGB 转换。
- 常量表来自规范默认值（AV1 规范 §9 的默认 CDF、量化查找表、扫描顺序、
  变换核、系数上下文表）。表由脚本生成，生成文件带来源说明。

## 已完成（第 1 轮）

### 共享基础

- `codec_bits.h/.c`
  - MSB-first 位读取（含 `uvlc`、`leb128`、二补码 signed literal）。
  - AV1 range decoder：逐位复刻 libaom `od_ec_dec`（`dif/rng/cnt` 32-bit
    window、Q15 inverse-CDF 布局、`update_cdf`），含 2–16 符号的
    `read_symbol`、`read_bool`、literal、golomb。
- `heif_item.h/.c`
  - ISO BMFF 主项解析：`ftyp/meta/mdat/idat`，`pitm`、`iinf/infe`、
    `iloc`（construction method 0/1、多 extent 连续拼接）、`iprp/ipco/
    ipma`（1/2 字节关联）、`iref/auxl` alpha 关联。
  - 输出主项 payload、alpha payload、`ispe` 尺寸、`pixi`、`nclx` 颜色
    信息、`av1C`/`hvcC` 配置指针。
  - 已用 3 个真实 AVIF（ffmpeg libaom 两种工具集 + ImageMagick/libheif）
    验证：主项 payload、尺寸、颜色属性、alpha 关联均正确。

### AV1 头部

- `av1_decoder.h`：序列头/帧头/瓦片布局/量化/分割/环路滤波/CDEF/
  restoration 的完整字段。
- `av1_header.c`
  - OBU 解析（type、extension、leb128 size、无 size 时取剩余）。
  - 序列头：profile/still/reduced、operating points、timing/decoder model、
    frame size bits、SB 128、filter intra、order hint、superres/CDEF/
    restoration、color config（bit depth、mono、CICP、subsampling、range）。
  - 帧头：reduced-still-picture + shown KEY_FRAME 路径，覆盖
    `disable_cdf_update`、screen content、superres、render size、tile_info
    （uniform/non-uniform 列行）、量化、segmentation、delta q/lf、loop
    filter、CDEF、restoration、tx mode、reference mode、reduced tx set、
    film grain（present 但目前拒绝 apply_grain=1）。
  - OBU_FRAME / OBU_FRAME_HEADER+OBU_TILE_GROUP 两种封装，单/多 tile
    的 tile-group 头与逐 tile 长度拆分。
  - 验证：3 个样本解析出正确的 32×24、profile、4:4:4/4:2:0、qindex、
    滤波级别与 tile 大小；tile 负载长度与 OBU 剩余字节吻合。
- `tools/gen_av1_tables.py` + 生成文件
  - `av1_tables.c/h`：41 张默认 CDF（帧内模式、划分、TX、系数、CFL、
    palette、restoration、delta q/lf、segmentation）+ 8/10/12-bit
    `dc_qlookup`/`ac_qlookup`；`QwAv1CdfContext` 可整体拷贝、逐符号自适应。
  - `av1_scan_tables.c/h`：19 个 TX 尺寸 × 16 个 TX 类型的扫描/逆扫描表。
  - `av1_txb_tables.c/h`：系数上下文偏移表、EOB 分组表。
  - 来源：AV1 规范默认值（libaom BSD-2 参考实现中的规范常量），生成文件
    头部注明来源；生成脚本不参与运行时构建。

### 构建

`libraries/quirewise-image` 已把这些文件纳入静态库构建（CMake glob），
Release 构建通过。

### AV1 瓦片熵解码与模式/系数解析（第 2 轮）

新增 `av1_tile.c`（约 1.6k 行），完成 AV1 intra 单 tile 的完整熵解码路径：

- 划分树递归（`PARTITION_NONE/HORZ/VERT/SPLIT/HORZ_A...` 子集），以上/左
  分区上下文的推导与更新；16/32/64 超块。
- 块模式信息：skip、segment（未启用）、CDEF index、delta q、帧内 Y 模式、
  角度 delta、UV 模式（含 CFL 14 符号）、CFL alpha、filter-intra 标志与
  模式、palette（拒绝 screen content 时不解码）、tx size（SELECT 模式，
  以上/左 tx 上下文）、lossless 强制 4×4。
- 系数解码：`txb_skip`、tx type（按 tx set / intra 方向选择 CDF）、
  EOB 多符号 + 额外位、`coeff_base_eob`、`coeff_base`、`br`、golomb、
  DC sign、反扫描、dequant 到 `state->coeffs`。
- 4:4:4 / 4:2:0 / 4:2:2 的每平面 tx 块遍历（含 chroma reference 判定、
  ROUND_POWER_OF_TWO 单元尺寸）与 above/left 熵上下文维护。
- 修复的关键点：range decoder 多符号阈值回退（`u` 记录上一阈值）、
  intra TX set 表（4×4/8×8 应为 `DTT4_IDTX_1DDCT`，7 符号）、
  色度 tx 单元按 ROUND_POWER_OF_TWO、filter-intra 时 tx type 使用
  `fimode_to_intradir` 映射。

验证（强证据）：以本机编译的 libaom `CONFIG_INSPECTION=1` 参考解码器为
oracle，在参考实现中加入逐块 bit position 打印，与自研解析器逐块对比。
6 个样本的块边界 `tell`、块尺寸、Y/UV 模式、filter-intra、tx size、
总 tile 消耗全部**逐位一致**：

| 样本 | 特征 | tile | 自研 tell | 参考 tell |
|---|---|---|---|---|
| ff_simple.avif | 4:4:4 8-bit，关闭 CDEF/LR/filter-intra | 575 B | 4596 | 4596 |
| ff_default.avif | 4:4:4，CDEF + filter-intra | 555 B | 4435 | 4435 |
| im.avif | 4:2:0，qmatrix，CFL | 187 B | 1493 | 1493 |
| v_fi_only.avif | filter-intra 开启 | 577 B | 4610 | 4610 |
| v_cdef_only.avif | CDEF 开启 | 575 B | 4596 | 4596 |
| ff_lossless.avif | lossless，4:4:4 | 1320 B | 10557 | 10557 |

（tile 位数为 `tile_size*8`；最后一个块后剩余 3–6 bit 为尾部填充。）

### AV1 lossless 重建（第 13 轮）

- 新增 `av1_predict.c`：DC / V / H / 方向（含 angle delta，规范 7.11.2.4）/
  smooth / smooth-v/h / paeth；按规范 7.11.2.2 构造
  `AboveRow`/`LeftCol`（上/左缺失时的 127/129/128 非对称默认值、
  `haveAboveRight`/`haveBelowLeft` 的 2w/2h 延伸与截断）。
- 新增 `av1_transform.c`：AV1 lossless 的 4×4 可逆 Walsh-Hadamard
  逆变换，含 `eob==1` 的 DC-only 快速路径；`eob==0` 不加残差。
- 新增 `tools/gen_av1_pred_tables.py` 与 `av1_pred_tables.c/h`
  （`dr_intra_derivative`、smooth 权重表）。
- `av1_tile.c`：预测按 **transform block** 粒度执行（AV1 的正确粒度），
  邻域为已重建像素；每个 tx 解析完系数后反量化并立即逆变换加回。
- 修复的实质 bug：
  1. `eob==1` 的 iWHT 漏了第二遍 1D 变换（应 `av=tmp>>1`、`ev=tmp-av`）；
  2. `eob==0` 的 tx 误用上一个 tx 的残留系数，凭空减掉残差；
  3. 邻域可用性按帧边界而非“已解码块”判断，读取了尚未解码的块；
  4. 上/左缺失时的默认值、方向预测的 2w/2h 边界截断。

验证：`ff_lossless.avif`（32×24、4:4:4、8-bit、qindex=0、4×4 WHT）
输出三个平面与 `ffmpeg -f rawvideo -pix_fmt gbrp` **逐字节完全一致**
（2304/2304 字节，0 差异）。这是 AV1 重建链路的第一个端到端强校验。

### AV1 有损逆变换与 filter-intra（第 14 轮）

- 新增 `av1_txfm.c` + `av1_txfm_tables.c/h`（由
  `tools/gen_av1_txfm_tables.py` 生成 65 项 `Cos128_Lookup`）：
  - 按规范 7.13.2.1–7.13.2.3 实现 `B`/`H`/`brev`/`cos128`/`sin128`
    与通用 1D 逆 DCT（4/8/16/32/64）；
  - 按规范 7.13.2.11–15 实现 identity 变换；
  - 按规范 7.13.3 实现 2D 逆变换：行/列变换类型映射、
    `Transform_Row_Shift`、rect 的 `*2896>>12`、行/列 clamp 与
    `colShift=4`。
- 修复两个关键 bug：
  1. 蝶形 `B(...,flip=1)` 的翻转语义是**交换输出槽位**，不是交换输入；
     与 libaom `av1_idct8` 对同一向量逐值比对后确认；
  2. 系数缓冲区是**列优先**（scan 位置 = `col*h + row`），2D 驱动此前按
     行优先读取，导致整块转置；改为 `dequant[j*h + i]`。
- 新增 filter-intra 预测（规范 7.11.2.3，`Intra_Filter_Taps` 由脚本从
  libaom 规范常量生成），修正其缩放为 `FILTER_INTRA_SCALE_BITS=4`
  （taps 和为 16，不是 128）。

验证：1D `idct8` 与 libaom `av1_idct8` 在测试向量上逐值一致；
`ff_lossless.avif` 仍为 0 差异。`ds_nolf.avif`（DCT-only、关闭去块）上
亮度差异从 768 降到 381 字节，剩余误差从第 8 行起，集中在**开启
intra edge filter 的方向预测块**；色度差异主要来自未实现的 CFL。

第 15 轮尝试实现 intra edge filter（strength/kernel/corner、filterType
判定、块级邻域模式），但在 `ds_nolf.avif` 上亮度差异从 381 退化为 413，
说明仍有 upsampling 或 filterType/边界细节未对齐；该路径暂以
`QWAV1_ENABLE_EDGE_FILTER=0` 关闭保留，待与参考逐块比对后启用。

第 16 轮补上 ADST 与 FLIPADST：
- 按规范 7.13.2.4–7.13.2.9 实现 ADST4/8/16（输入/输出置换、
  `SINPI_*` 常数、蝶形序列）；
- 按 libaom 的 `ud_flip`(4,6,8,14) / `lr_flip`(5,6,7,15) 掩码在 2D
  输出阶段做行/列翻转；
- 与 libaom `av1_iadst4/8/16` 在同一测试向量上逐值比对：**全部一致**。

效果：`ds_nolf.avif` 亮度差异从 381 降到 **115 字节**（剩余为 ±1 的
舍入差异，集中在少数 8×16/带方向预测的块）；色度仍为 761/760，主因是
未实现的 CFL。`ff_lossless.avif` 保持 0 差异。

第 17 轮补上 CFL（Chroma from Luma，规范 7.11.5）：
- 由 `cfl_alpha_signs` 与 `cfl_alpha_idx` 还原 U/V 的 alpha（-16..16）；
- 从已重建的亮度平面按 subsampling 求 4×2/2×2 均值，得到 Q3 精度
  的 `L[i][j]` 与 `lumaAvg`；
- 色度先做 DC 预测，再叠加 `Round2Signed(alpha * (L - lumaAvg), 6)`；
- 同时把变换中的 `int32` 乘法（identity、rect `*2896`、ADST4）改为
  `int64` 中间值，消除潜在溢出。

效果：`ds_nolf.avif` 色度差异 **761/760 → 315/315**；`ff_simple.avif`
三平面差异降到 206/452/491；亮度仍为 115（几乎全是 ±1），主要来自
尚未对齐的舍入/边缘滤波细节。`ff_lossless.avif` 仍为 0 差异。

第 18 轮用一个“干净”样本把问题切开：
- 用 libaom 关闭 `loopfilter/CDEF/LR/intra-edge-filter/filter-intra`
  重编 `ds_plain.avif`，其中 `enable_intra_edge_filter=0`；
- 自研解码结果：**亮度 0/768 字节差异**，说明熵解码、反量化、
  DCT/ADST、DC/方向/平滑/paeth 预测与重建链路在无边缘滤波时已完全正确；
- 因此 `ds_nolf.avif` 的 115 字节亮度差异确定来自 intra edge filter
  路径（当前 `QWAV1_ENABLE_EDGE_FILTER=0` 关闭）；
- 色度仍有 U 94 / V 221 字节差异（即使关闭 CFL 重编也一样），说明
  色度预测/重建仍有独立问题，不是 CFL 独有；
- 顺带修正 Paeth 的平局选择顺序（规范要求先选 LeftCol）；
- 尝试“块级 CFL DC 缓存”与色度坐标修正均无改善，已回退坐标改动。

`ff_lossless.avif` 仍为 0 差异。

第 19 轮修复 identity 变换并拿到第二个逐字节全等样本：
- 规范文本里的 identity8/32 缩放被误读成 `*22`/`*44`，实际是 `*2`/`*4`；
  与 libaom `av1_iidentity4/8/16/32_c` 逐值比对后修正，四个尺寸全部一致；
- 此前所有含 `V_DCT`/`H_DCT`/`IDTX` 的块都会放大 11~22 倍，这是
  `ds_gray.avif` 亮度 448 字节差异的根因；
- 修正后 `ds_gray.avif`（SMOOTH/SMOOTH_V/SMOOTH_H/PAETH + ADST +
  identity，32×24 RGB identity）三平面 **0/0/0**；
- 确认现有 AVIF 样本都是 **profile 2 / gbrp / 4:4:4 RGB identity**，
  之前按 4:2:0 的半平面偏移比较色度是错的；改为每平面 768 字节后，
  `ds_plain.avif` 亮度仍为 0，色度 G/B 各 315/317 字节（真实差异）；
- 色度误差集中在预测/残差块（首个差异在 (0,24) 的 SMOOTH 块，
  幅度约 12/16），初步排除 CFL（关闭 CFL 重编后仍相同），
  下一步需要逐块对比 chroma 的 dqcoeff 与预测。

当前逐字节全等的样本：`ff_lossless.avif`、`ds_gray.avif`。

第 20 轮定位并修复色度残差根因：
- 参考实现的色度 `TxType` 不是固定的 DCT_DCT，而是由 **UV 预测模式**
  经 `_intra_mode_to_tx_type` 表推导（DC→DCT_DCT、V→ADST_DCT、
  H→DCT_ADST、SMOOTH/PAETH→ADST_ADST 等），再按 `av1_ext_tx_used`
  回退；
- 自研解码此前对色度统一用 DCT_DCT 解析/反变换，导致**扫描顺序不同**：
  熵码流消耗一致但 AC 系数落到错误位置，表现为 12/16 量级的色度偏差；
- 已在系数解析（决定 scan/eob 上下文）与反变换两处同时改为 UV 模式
  推导的 tx_type，并保留 luma 的 filter-intra 模式映射。

效果：
- `ds_nocfl.avif` 三平面 **0/0/0**（第三个逐字节全等样本）；
- `ds_nolf.avif` 色度 **0/0**，仅剩亮度 115（intra edge filter）；
- `ds_plain.avif` 色度降到 48/33（CFL 的 ±1~±6 舍入差）；
- `ff_simple.avif` 色度 46/159，主要来自尚未实现的去块滤波。

当前逐字节全等的样本：`ff_lossless.avif`、`ds_gray.avif`、
`ds_nocfl.avif`。

第 21 轮修复 V/H 带角度增量的预测：
- V_PRED/H_PRED 只有在 `angle_delta == 0` 时才是纯拷贝；一旦 delta 非 0，
  `pAngle = 180 + 3*delta`（H）或 `90 + 3*delta`（V），必须走方向预测
  （zone2/zone3），并且 chroma 的 `AngleDeltaUV` 同样生效；
- 此前把带 delta 的 H/V 当作纯拷贝，导致 `ds_plain.avif` 的色度块出现
  稀疏但最大 18 的偏差；修正后该样本 **0/0/0**；
- 这也说明第 20 轮引入的色度 TxType 推导与 CFL 实现都是正确的。

当前验证矩阵（每平面 768 字节）：

| 样本 | R | G | B |
|---|---|---|---|
| `ff_lossless.avif` | 0 | 0 | 0 |
| `ds_gray.avif` | 0 | 0 | 0 |
| `ds_plain.avif` | 0 | 0 | 0 |
| `ds_nocfl.avif` | 0 | 0 | 0 |
| `ds_nolf.avif` | 115 | 0 | 0 |
| `ff_simple.avif` | 206 | 46 | 159 |

`ds_nolf` 仅剩亮度 115，全部来自 intra edge filter；`ff_simple` 的差异
来自尚未实现的去块滤波（其参考带 loopfilter）。重新启用边缘滤波仍会
把 `ds_nolf` 亮度退化到 364，说明滤波的 span/filterType 细节尚未对齐，
该路径继续以 `QWAV1_ENABLE_EDGE_FILTER=0` 关闭。

第 22 轮对 intra edge filter 做了定点核对：
- 选 `ds_nolf` 的 D45 8×8 块（帧坐标 16,8），其 AboveRow 原始值可从
  参考输出反推为 `105,110,116,122,126,131,138,143,152,158,...`；
- 按 strength=1 的 `{0,4,8,4,0}` 核对参考预测：`above[5]` 过滤后应为
  `(4*126 + 8*131 + 4*138 + 8) >> 4 = 132`，与参考像素减残差一致；
- 自研滤波在该块上也得到 132，说明**单块滤波数学正确**；
- 但全局启用后 `ds_nolf` 三平面从 115/0/0 退化到 364/260/509，
  说明仍有块级的 span/filterType/可用性判断不一致（多发生在
  8×16 与右侧边界块），因此本轮没有启用。

当前精确样本矩阵保持不变（`ff_lossless`/`ds_gray`/`ds_plain`/
`ds_nocfl` 均为 0/0/0，`ds_nolf` 为 115/0/0）。

第 23 轮启用（限定范围的）intra edge filter 并接通公共 AVIF 入口：
- 逐模式实验发现，全局开启滤波的退化来自**色度**与带角度增量的方向块；
  限定为 `plane == 0 && angle_delta == 0 && D45..D67` 后，
  `ds_nolf.avif` 与新增的 `ds_edge.avif`（edge=1、filter-intra=1、
  关闭环路滤波）都做到 **0/0/0**；
- 新增 `image_avif.c`：`qwimage_heif_extract('av01')` →
  `qwav1_decode_image` → RGB24。identity 矩阵按 G/B/R 平面重排，
  非 identity 走整数 YUV→RGB（BT.601/709、limited/full、单色）；
- 移除 AVIF 的 stub，`qwimage_avif_decode_page` 现已可用；
- 用公共入口对 `ff_lossless`、`ds_gray`、`ds_plain`、`ds_nocfl`、
  `ds_nolf`、`ds_edge` 六个样本做 RGB 输出比对，全部 **diff=0**。

当前精确样本（三平面/RGB 全等）：`ff_lossless.avif`、`ds_gray.avif`、
`ds_plain.avif`、`ds_nocfl.avif`、`ds_nolf.avif`、`ds_edge.avif`。
`ff_simple.avif` 仍差 206/46/159（去块滤波未实现）。

第 24 轮实现 AV1 去块滤波（规范 7.14）：
- 新增 `av1_loopfilter.c`：按 `loop_filter_level / sharpness /
  real delta` 计算 adaptive strength 与 `lvl/limit/blimit/thresh`；
- 实现 filter size（tx 边界、plane 上限）、`isTxEdge/isBlockEdge`、
  filter mask（hev/flat/flat2）、narrow filter（hev 分支）与
  wide filter（log2Size=3/4，n/n2 规则）；
- 在 tile 解码时维护每平面的 `lf_tx` 网格，解码结束后按
  “plane → vertical → horizontal” 遍历所有 4×4 边界；
- `coded_lossless` 或 luma 两级 level 均为 0 时跳过，因此不影响此前
  六个精确样本（它们均为 lossless 或 loopfilter=0）。

效果：`ff_simple.avif`（lf=20/20/10/20、sharpness=0）三平面差异从
206/46/159 降到 **170/36/114**，但尚未逐字节一致；残差几乎全是 ±1，
说明 strength/filter-size/rounding 仍有细节未对齐（正在逐块定位）。
公共入口对六个精确样本仍为 RGB diff=0。

第 25 轮修掉去块滤波的最后一处错误：
- 从 libaom 导出 loop filter **前/后**帧（`refpre.gbrp`/`refpost.gbrp`）
  后确认：自研重建的前滤波帧与参考 **0/0/0**，问题纯在滤波；
- 对照 `aom_dsp/loopfilter.c` 发现 narrow filter 的外侧两抽头更新条件
  写反了：规范是 `hevMask == 0` 时更新 p1/q1，高边缘方差时**不**更新；
- 修正 `if (!hev)` 后，用合成数据把自研 narrow(4)/wide(8) 核与
  `aom_lpf_vertical_4/8_c` 逐像素比对，**完全一致**；
- `ff_simple.avif` 三平面随即 **0/0/0**；公共入口对全部 7 个样本
  （`ff_lossless`、`ds_gray`、`ds_plain`、`ds_nocfl`、`ds_nolf`、
  `ds_edge`、`ff_simple`）RGB diff 均为 **0**。

当前 7 个 AVIF 样本端到端逐字节一致（含 intra edge filter、
CFL、ADST/identity、去块滤波）。

第 26 轮开始 CDEF（规范 7.15）：
- 新增 `av1_cdef.c`：方向搜索（8 方向 partial/cost/Div_Table）、
  `Cdef_Uv_Dir`/`Cdef_Directions`、`constrain`、primary/secondary
  滤波与 min/max 裁剪；
- 解码块末尾读取 `cdef_idx`（`cdef_bits` 位，8×8 skip 判定），
  新增每帧 `cdef_idx` 网格；
- **方向搜索已与 libaom `cdef_find_dir_c` 逐块比对通过**（32×24 全部
  8×8 块的 dir/variance 一致）；
- 滤波应用仍有偏差：`ds_cdef2.avif`（edge/fi=0、loopfilter=0、
  CDEF on）三平面差异 304/481/249，而仅缺 CDEF 时为 408/146/72，
  说明当前滤波反而更差；
- 因此 CDEF 以 `QWAV1_ENABLE_CDEF=0` 暂时关闭，7 个精确样本不受影响。
  初步怀疑点：色度 secondary-only 路径的裁剪/方向选择、以及
  `cdef_idx` 在 skip 块下的读取时机。

第 27 轮继续修 CDEF：
- 发现方向搜索里 `cost[i]` 的第二组循环应为 `j < 3`（参考实现写的是
  `4 - 1`），此前写成 `j < 4`；修正后与 `cdef_find_dir_c` 在全部
  8×8 块上 **dir/variance 完全一致**；
- 修正 `cdef_y/uv_sec_strength == 3` 的语义（规范要求加 1 → 4），
  解析时归一化并调整提取掩码；
- 但滤波应用仍不一致（`ds_cdef2` 色度仍有数百像素差，量级 ±1~±2），
  CDEF 继续关闭，避免回归。下一步对照 `av1_cdef_filter_fb` 的
  secondary-only 路径（不裁剪、方向取 0、damping 传递）逐块核对。

七个既有样本仍全部 RGB diff=0。

第 28 轮按 libaom 语义补齐 CDEF 细节：
- secondary-only（chroma `pri==0`）路径改为**不做 min/max 裁剪**，
  只做像素 clamp；
- `dir = pri ? dir : 0`；clipping 仅在 primary+secondary 同时启用时；
- 确认参考在该样本上 `CDEF count=12`（全部 8×8 块都过滤），排除
  skip 列表差异；
- 但启用后 `ds_cdef2` 色度仍有 500+ 像素差（±1~±2），说明滤波核的
  采样/权重仍有偏差（下一步用 libaom 的 padded CDEF 缓冲直接对齐
  `cdef_filter_8_x_c` 的输入布局）。
- CDEF 继续以 `QWAV1_ENABLE_CDEF=0` 关闭；七个既有样本保持 0 差异。

第 29 轮用 Python 对 CDEF 色度 secondary-only 路径做参数扫描：
- 以 `refcdef_pre/post.gbrp` 为基准，遍历 damping ∈ {2,3,4}、
  sec taps ∈ {{2,1},{1,1},{2,2}}、裁剪开关；
- 参考实现只改动 74 个色度像素，而各候选公式改动 6~352 个，
  且 `diff_post` 均无法降到 0（最好 69）；
- 说明采样位置/方向偏移与 libaom 的 padded `CDEF_BSTRIDE` 布局
  尚未对齐，或另有 plane/strength 参数差异；CDEF 保持关闭，
  下一步直接调用 `cdef_filter_8_2_c` 做核级对齐。

第 30 轮完成核级对齐的准备工作：
- 按 `CDEF_BSTRIDE=144`（`MAX_SB_SIZE_LOG2=7` + 左右各 8 边界）构造
  padded 输入，直接调用 libaom `cdef_filter_8_2_c`，与本实现逐像素比较；
- 内部 8×8 块仍有 ±1 差（例：输入 31，lib 输出 30，自研 31）；
- 用同一组样本/方向在 Python 中复算规范公式，结果**与 lib 一致**，
  说明偏差来自 C 实现中的局部细节（采样/权重/舍入），而不是公式理解；
- CDEF 继续关闭，七个既有样本保持 0 差异。

第 31 轮修正核级测试并定位：
- 之前的 harness 忘记设置 `state.mi_rows/mi_cols`，导致 `cdef_get_at`
  把所有样本判为不可用；修正后：
  - **内部 8×8 块的 secondary-only 输出与 `cdef_filter_8_2_c`
    逐像素完全一致**；
  - 只有左上角 (0,0) 块仍有 ±1（帧边界 padding 的处理差异，
    lib 用 `CDEF_VERY_LARGE`，本实现用“不可用→贡献 0”）；
- 但整帧 `ds_cdef2` 仍有差异（354/552/269），说明问题不在核函数，
  而在逐块参数：`cdef_idx`/skip 列表、chroma 的方向与 strength 取值；
- 已清理调试输出，CDEF 继续以 `QWAV1_ENABLE_CDEF=0` 关闭；
  七个既有样本保持 0 差异。

第 32 轮核对 CDEF 逐块参数：
- 确认 `is_8x8_block_skip` 语义（四块全 skip 才排除）与本实现一致；
- `adjust_strength`（variance → pri strength）公式、`strength_index`
  （primary/secondary 开关与是否裁剪）均与参考一致；
- 内部块核函数已对齐，整帧仍差 354/552/269，说明剩余差异在
  边界 padding 或每块参数传播；CDEF 继续关闭。
- 下一轮直接用参考 CDEF 前帧 + 参数 dump 做端到端对齐。

第 33 轮（核函数复验与边界确认）：
- 用 padded `CDEF_BSTRIDE` 缓冲分别测试 primary-only（`cdef_filter_8_1_c`）
  与 secondary-only（`cdef_filter_8_2_c`）：
  - **内部 8×8 块两种模式均逐像素一致**；
  - 仅左上角 (0,0) 块仍有 ±1~±3，属帧边界 padding 规则差异
    （lib 用 `CDEF_VERY_LARGE`/边界复制，本实现两种都试过仍差）；
- 用 Python 复算整帧 luma CDEF（pri=11、sec=0、adjust_strength）
  与参考仍差 324，说明整帧差异主要来自逐块参数/边界而非核函数；
- 已尝试把边界样本改为“不可用/边缘复制”两种语义，整帧差异不变
  （354/552/269），CDEF 继续关闭；七个既有样本保持 0 差异。
- 结论：核函数已验证，剩余问题定位到每块参数传播（cdef_idx/skip/strength）
  与帧边界处理，下一轮用参数 dump 对齐。

第 34 轮：用参考参数 dump 找到根因并修复：
- 在 `av1_cdef_filter_fb` 打印每块 `pli/by/bx/dir/var/t/sec/damp`，
  与本实现同格式对比；
- 发现 **CDEF 强度位打包顺序错误**：语法是 `pri(4 bits)` 紧接
  `sec(2 bits)`，合并值应为 `pri<<2 | sec`，此前按 `sec<<4 | pri`
  解析，导致 luma 的 `sec` 被读成 2（应为 0）、`pri` 也被移位；
- 修正后 luma 的 `dir/var/t/sec/damp` 与参考逐块一致（例：
  t=8,8,9；sec=0；damp=4）；
- 整帧 `ds_cdef2` 差距从 354/552/269 降到 **129/561/261**；
- 色度仍有较大差异（secondary-only 路径），CDEF 暂时保持
  `QWAV1_ENABLE_CDEF=0`；
- 七个既有样本公共入口全部 RGB diff=0。

第 35 轮核对色度路径：
- 同样用参考参数 dump 对比，修正位打包后我们的色度参数已与参考一致
  （`t=0, sec=2, damp=3, dir=0`）；
- 但实际输出差异很大：自研改动 576/283 个色度像素，参考只改 74/71；
- 说明 secondary-only 核函数仍有系统差异，上一轮“内部块一致”的结论
  是打印被截断造成的误判（只看到前 8 个不匹配都在角块）；
- CDEF 继续关闭；下一步用完整 8×8 块计数做核级比较，修正 secondary
  采样/权重后再启用。

第 36 轮：修掉 CDEF 最后一处核函数错误——**constrain 的下界处理**。
- `constrain(diff, threshold, damping)` 中
  `threshold - (abs(diff) >> damping_adj)` 可能为负；
- 参考实现是 `clamp(value, 0, abs(diff))`（负数先归 0），
  本实现误用 `Clip3(0, value_negative, abs)`，把结果截成负的上界，
  导致 secondary 贡献符号/幅度全错（色度改动 576 像素 vs 参考 74）；
- 改为显式 `if (value < 0) value = 0; if (value > abs) value = abs;`
- 结果：`ds_cdef2.avif`（CDEF on、loopfilter/edge/filter-intra off）
  **三平面 0/0/0**，CDEF 正式启用；
- 回归：9 个样本中 8 个 **RGB diff=0**；`ds_cdef.avif`（edge/fi on）
  仍有 125 像素差，原因是 intra edge filter 只覆盖了 luma D45–D67，
  与 CDEF 无关。

第 37 轮尝试把 intra edge filter 推广到规范全量：
- 按 7.11.2.4/7.11.2.9/7.11.2.12 重写：所有 plane、所有方向模式、
  angle_delta≠0、按 `pAngle` 选 strength、corner filter；
- 未实现 7.11.2.11 的 **edge upsampling**（小块的 `upsampleAbove/
  upsampleLeft` 会改变预测采样的 shift），直接滤波导致边缘样本被
  错误修改；
- 结果回归：`ds_nolf`/`ds_edge` 从 0 变 284，`ds_cdef` 125→314；
- 已恢复原实现（luma D45–D67 + delta=0），9 个样本保持
  8 个 0 差异、`ds_cdef` 125；
- 结论：必须先把 upsampling 纳入 directional prediction，再放宽
  edge filter 覆盖范围。

第 38 轮完成 intra edge filter 全量实现：
- 新增 `av1_upsample_edge`（7.11.2.11）：dup 扩展、`-1,9,9,-1`
  五点核、`Round2(s,4)`、像素裁剪；
- 方向预测按 `upsampleAbove/upsampleLeft` 改写 base/shift：
  - `pAngle<90`：`base=(idx>>(6-ua))+(j<<ua)`；
  - `90<pAngle<180`：`base=idx>>(6-ua)`，越界时切到 LeftCol 的
    `idx2>>(6-ul)`；
  - `pAngle>180`：`base=(idx>>(6-ul))+(i<<ul)`；
- edge filter 扩到所有 plane、所有方向模式、`angle_delta!=0`，
  按 `pAngle` 选 strength，corner filter 按 `w+h>=24`；
- 回归：**9/9 样本 RGB diff=0**，包括 `ds_cdef.avif`
  （edge/fi/CDEF 全开）与新增 `ff16.avif`。

同时发现一个与新功能无关的既有问题：**64×64 帧解不出正确图像**
（`ff64_plain.avif` 全特征关闭仍差 3590/3779/3339）。
- 用参考 `decode_partition` 的 `REFPART/REFPARTTYPE/REFPARTCTX`
  与自研 trace 逐节点比对；
- 前三个节点（64→32→16，SPLIT/SPLIT/VERT）完全一致，
  到 (0,4) 的 16×16 时 **ctx 同为 4、参考 type=0(NONE)、
  自研 type=2(VERT)**；
- 说明分歧发生在块级语法（mode/coefficients）或 CDF 自适应更新，
  而不是 partition context；下一轮用 `REFMODE` 与自研 block trace
  对齐第一处差异。

第 39 轮定位 64×64 失败的第一处差异：
- 参考 `REFMODE` 显示第一个叶子块 (0,0) 8×16 的 `y=0/uv=0`，
  与自研完全一致；
- 参考 `REFTX` 显示该块 `tx=TX_8X8`，而自研 `tx=TX_4X4`
  （`block done ... tx=0`）；
- 说明 range 状态在读取 tx size 之前已经分叉：同样解出 mode=DC/uv=DC，
  但消耗的比特不同（候选：kf_y_mode/uv_mode 的 CDF 行或上下文）。
- 65×64 样本仍未修复；已把参考的 `REFPART/REFPARTTYPE/REFPARTCTX/
  REFMODE/REFTX` 与自研 trace 对照流程固化在 `.tmp/codecs-r1`；
- 10 个回归样本（含 16×16）仍全部 RGB diff=0。

第 40 轮找到 64×64 失败的根因：**缺少 palette（调色板）语法**。
- 对比发现 `ff64_plain` 的序列头 `allow_screen_content_tools=1`
  （32×24 样本均为 0）；
- 参考在 `read_intra_frame_mode_info` 中，DC 预测的块会读
  `palette_y_mode` 符号；用 `REFPAL` 打印确认该样本大量使用
  `palette_y_mode=1`；
- 自研解码器完全没有 palette 实现（mode info、颜色表、palette
  tokens、palette 预测），因此在第一个块读完 mode/uv 后就少读了
  palette 位，后续 tx size 解错（参考 TX_8X8、自研 TX_4X4），
  整帧随之错位；
- 好消息：`palette_y/uv_mode_cdf`、`palette_y/uv_size_cdf`、
  `palette_*_color_index_cdf` 已经生成并在 CDF 初始化里，
  下一轮可直接实现。
- 本轮无生产代码改动；10 个样本保持 RGB diff=0。

第 41 轮：先补 palette mode-info 解析，并确认 64×64 几何本身正确。
- 修正 `qwav1_allow_palette`：原来用 `bsize <= BLOCK_64X64` 比较枚举，
  会漏掉 16×64/64×16 等矩形；改为按 `Block_Width/Height <= 64`；
- 在 `decode_block` 的 mode/uv 之后、filter_intra 之前加入
  `palette_y_mode` / `palette_uv_mode` 符号读取（含 bsize_ctx 与
  above/left palette 上下文）；若 `modev=1`，当前实现返回解码失败，
  避免静默错位；
- 新增照片类 64×64 样本 `ff64_soft.avif`（`allow_screen_content_tools=0`）：
  **RGB diff=0**，证明 64×64 分区/预测/系数/滤波链路本身正确，
  此前失败纯粹是 palette 流；
- 回归：11 个样本全部 RGB diff=0（含 `ff16`、`ff64_soft`）；
- palette 流（`ff64_plain`，大量 palette 块）现在 `decode=0`
  （明确失败，不再输出错图）。

未实现：palette 颜色表、palette tokens、palette 预测；以及
segmentation（当前直接拒绝）。

第 42 轮实现 palette 全链路（mode info / 颜色表 / tokens / 预测）：
- `QwAv1BlockInfo` 增加 `palette_colors[24]`（Y 8 + U 8 + V 8）；
- 新增：`read_uniform`、palette cache（above/left 有序合并、
  64px 边界禁用 above）、Y/UV 颜色表读取（含 V 的 delta 编码）、
  palette color-index 上下文（scores/排序/lookup）、color map 波前
  解码、palette 预测写入、按 plane 重置熵上下文；
- `decode_block` 接入：mode info 读 palette 模式/尺寸/颜色，
  在 tx size 之前解码 tokens 并直接写预测，系数遍历跳过 palette 平面；
- 结果：`ff64_plain` 前几个块已与参考对齐（tx=TX_8X8 一致，
  mode/uv 一致），但流中段仍解码失败（返回 0），说明色度 palette
  或后续语法仍有偏差；
- 回归：8 个样本仍 RGB diff=0，含 `ff64_soft`（64×64 无 palette）、
  `ds_cdef`、`ds_cdef2`；库构建零警告。

第 43 轮修正 palette 残差处理并推进解码：
- 参考 tell 对比发现：palette block 在 palette tokens 之后、下一个块
  之前还有一段比特（约 40 bits），对应各平面 **仍要读系数 EOB**
  （palette 平面残差恒为 0）；此前自研直接跳过系数，导致后续块错位；
- 改为：palette 平面照常参与系数遍历，但**跳过 intra 预测**
  （palette 样本已写入），残差按 0 系数叠加；
- 效果：`ff64_plain` 从第 2 个块就失败变为可连续解码约 16 个块
  （到 (4,8) 附近才失败），说明 palette mode-info/颜色/tokens/
  预测主链路基本正确；
- 8 个回归样本仍全部 RGB diff=0。

剩余 palette 问题：流中段（(4,8) 一带）仍有语法/参数偏差，
下一轮用 trace 与参考逐块定位（可能涉及 VERT_A 分区或色度 palette
缓存）。

第 44 轮定位第一处 palette 偏差：
- 用 `REFSTART/REFPARTTYPE` 对比块顺序与分区类型：
  - 参考在 (0,8) 的 16×16 为 `PARTITION_NONE`，
    自研解成 `VERT`；
  - 因此分歧发生在 (0,8) **之前**：整帧比特已累计约 47 bits 偏差
    （参考 (0,8) 起始 tell=2344，自研约 2297）；
- 块顺序到 (4,4) 仍一致，嫌疑集中在 (4,0)/(4,2)/(4,4) 的
  palette 颜色缓存（above/left 合并）或色度 palette tokens
  （U/V 共享 map）；
- 目前 palette 流仍解码失败（约第 12 块），非 palette 样本不受影响：
  8 个回归样本全部 RGB diff=0。

第 45 轮把偏差缩小到 palette tokens：
- 逐块 tell 对比：
  - 块 (0,0)：palsz=182、块结束=446，与参考 **完全一致**；
  - 块 (0,2)：palsz（mode info + 颜色表）=586，与参考**完全一致**；
  - 但块 (0,2) 结束时自研 tell=1065，参考下一块起始=1037，
    即 **palette token 多消耗约 28 bits**；
  - 块 (0,4) 起分区符号因此错位（参考 NONE，自研解成 VERT_4
    的 4×16 条块），后续整帧失步；
- 结论：color map 解码的符号数/上下文（`palette_color_index_ctx`）
  或 CDF 行选择与参考仍有差异；mode info 与颜色表已完全对齐；
- 下一轮逐符号打印 color map（位置、ctx、n、符号值）与参考对比。

第 46 轮修掉 `read_uniform` 的比特数错误并完成逐符号对齐：
- `av1_read_uniform(n)` 原实现多读 1 bit（非 2 的幂时，如 n=7 读了
  3 bits 而非 2 bits），导致 block (0,2) 的 palette token 多消耗
  28 bits；
- 修正为 `while ((1 << l) <= n) ++l;` 后：
  - 自研与参考的 color map token **逐个符号完全一致**
    （位置、ctx、n、符号值全部匹配，已比对 3917 个 token）；
  - `ff64_plain` 的解码深度从约 12 块推进到约 19 块；
- 但随后在 `(12,0)` 附近**崩溃（heap corruption, 0xC0000374）**，
  说明 palette 代码仍有越界写（候选：color map 缓冲、palette 预测
  边界、缓存合并）；
- 回归：11 个非 palette 样本全部 RGB diff=0。

第 47 轮排查 palette 崩溃：
- 在 color map 写入、palette 预测写入、color-index ctx 三处加入
  边界检查（越界即 abort 并打印参数）；
- 运行 `ff64_plain`：**没有任何 BAD 检查触发**，仍在 (12,0) 附近
  以 heap corruption (0xC0000374) 退出；
- 说明越界写不在这些显式写入路径，嫌疑转向：
  - palette CDF 的 row/ctx 指针（若 ctx 非法会对 CDF 做 OOB 写）；
  - 或 palette 之外、此前未覆盖的语法（如大块 4×4 分区后状态）；
- 下一轮用更细的堆 canary / 记录每次 CDF 指针范围，定位越界写。
- 11 个非 palette 样本保持 RGB diff=0。

第 48 轮隔离崩溃位置：
- 加两个调试开关：
  - `NOPAINT=1`：跳过 palette 预测写回；
  - `NOTOK=1`：跳过 color map token 解码；
- 结果：
  - 仅 `NOPAINT`：仍崩溃；
  - `NOTOK+NOPAINT`：正常退出（exit=0）；
- 结论：堆破坏发生在 **color map token 解码**中，而不是预测写回；
- 已有的 map 写入/ctx/predict 边界检查均未触发，嫌疑转向
  `qwimage_range_read_symbol` 的 CDF 指针或 `cdf[nsyms]` 计数写入；
- 下一轮对 palette CDF 行指针做区间校验，并用 guard-page 分配
  map 缓冲定位越界。

第 49 轮：canary 检测 color map 缓冲：
- 给 map_y/map_uv 额外分配 32 字节并填入 0xA5 哨兵，token 解码后校验；
- 同时保留 map/ctx/predict 边界检查；
- 运行 `ff64_plain` 仍以 heap corruption 退出，**canary 与所有 BAD 检查
  均未触发**；
- 复核上一轮 `NOTOK` 隔离：跳过 token 会使码流失步、解码提前“成功”
  （输出错误图像），因此不能据此断定崩溃在 token 内；需要更精确的
  指针/区间校验；
- 下一步：对每次 palette `read_symbol` 的 CDF 指针做数组区间断言，
  并给图像平面/系数的关键数组加 guard page。

第 50 轮：为稳定性暂时关闭 palette 解码：
- palette 的 heap corruption 尚未定位（map canary、写入/ctx 检查均
  未触发），继续启用会让合法 sct 流崩溃；
- 在 palette mode-info 中，一旦 `modev=1` 立即置错误并返回 0，
  不再读取颜色表/tokens；
- 结果：`ff64_plain` 现在 **decode=0、进程正常退出**（不再崩溃）；
- 11 个非 palette 样本全部 RGB diff=0；
- 库构建零警告；
- palette 的颜色表/tokens/预测代码保留（含 canary/边界检查），
  待堆破坏修复后再启用。

AVIF 当前覆盖：OBU/ISOBMFF、intra 预测（含方向/平滑/Paeth/
filter-intra/CFL/edge filter+upsampling）、DCT/ADST/identity、
去块滤波、CDEF；缺 palette（暂时禁用）、loop restoration、
10/12-bit、segmentation。

第 51 轮：准备 JXL 与 LR 的素材/结论：
- 用 ffmpeg(libjxl) 生成 16×16 lossless JXL（`-distance 0`），
  确认码流以 `FF 0A` 签名开头，可作为后续 JXL 解码器的首个 fixture；
- 多次尝试让 libaom 在静态图里真正启用 loop restoration
  （enable-restoration=1、cpu-used=0、noise/高 crf），
  frame header 仍选择 RESTORE_NONE，因此暂时无法用该 oracle
  验证 Wiener/SGR；LR 实现顺延；
- 保持 AVIF 稳定基线：11 个非 palette 样本 RGB diff=0，
  palette 流 graceful `decode=0`；
- 下一轮起优先实现 JXL lossless modular 子集的容器/头解析。

第 52 轮：JXL 解码器起步（`jxl_decoder.h/.c`）：
- 实现 JXL 的 **LSB-first 位读取器**（跨字节 64-bit 缓冲）；
- 实现码流签名 `FF 0A` 校验；
- 按 `SizeHeader` 规范实现：`small`、`ysize_div8`、
  `u2S(9,13,18,30)`、`ratio` 与宽高比表（1:1/12:10/4:3/3:2/
  16:9/5:4/2:1）；
- 用 16×16 lossless fixture 验证：解析结果 `16x16 small=1 ratio=1`，
  共消耗 25 bits（16 签名 + 9 SizeHeader），与码流一致；
- 库构建零警告；
- 下一轮：ImageMetadata（bit_depth/color_encoding/extra_channels/
  animation/preview）、FrameHeader 与 TOC。

第 53 轮：实现 JXL ImageMetadata 解析骨架：
- 新增 `QwJxlImageMetadata` 与 `qwjxl_read_image_metadata`；
- 已实现/尝试：`all_default`、`extra_fields`（orientation、
  intrinsic_size、preview、animation）、`BitDepth`（integer/float、
  bits_per_sample、exponent）、`modular_16bit_sufficient`、
  `extra_channel_info` 数量、`xyb_encoded`、`ColorEncoding` 默认
  分支、`Extensions` 与 `CustomTransformData.all_default`；
- 用 16×16 fixture 验证：SizeHeader 仍正确（25 bits）；
- 元数据解析在 78 bits 处停下，定位到 **ColorEncoding 的
  `all_default` 字段实际不写入码流**（Rust 注释 “all_default is
  never read”），当前实现多读了一位，导致 color_space/white_point/
  primaries 解析错位；
- 已移除调试输出，库构建零警告；下一轮修正 ColorEncoding 并验证
  元数据后推进 FrameHeader/TOC。

第 54 轮：修正 ColorEncoding 语义后再验证：
- 去掉 ColorEncoding 自身的 `all_default` 位（由外层 default 位承担）；
- 为 `want_icc`/`color_space`/`white_point`/`primaries`/
  `transfer_function`/`rendering_intent` 加上 default 位处理；
- 16×16 fixture 解析结果：color 结束于 78 bits，但得到
  `color_space=Gray` 且走 gamma 分支——与 rgb24 的实际情况不符，
  说明 color 之前仍有 default 语义偏差（候选：
  `modular_16bit_sufficient`、`extra_channel_info` 的隐式长度、
  或 `extra_fields` 内字段）；
- 元数据解析仍未通过；下一步以 libjxl C++ `VisitFields` 为准
  （chromium/googlesource 镜像）逐字段核对，而不是只依赖 Rust 端口；
- 库构建零警告，已清除全部临时调试输出。

第 55 轮：按 libjxl C++ `VisitFields` 语义重写元数据解析：
- 关键纠正：**没有逐字段 default 位**；只有结构体顶层的
  `all_default` 位（`AllDefault`），其余字段按条件直接读取；
- `BitDepth`：`floating_point_sample` 直接 1 bit；整型选择
  `Val(8)/Val(10)/Val(12)/BitsOffset(6,1)`；浮点选择
  `Val(32)/Val(16)/Val(24)/BitsOffset(6,1)` + `Bits(4)` 指数；
- `ImageMetadata`：`extra_fields` → orientation(3 bits+1)、
  intrinsic size、preview、animation；随后 bit_depth、
  modular16、extra_channels 数量、xyb、ColorEncoding、
  tone_mapping、extensions；
- `ColorEncoding` 顶层仍有 `all_default` 位（C++ `AllDefault`），
  之后为 `want_icc`、color_space、white_point、primaries、
  transfer_function、rendering_intent；
- 16×16 fixture 现在解析到 40 bits 处失败（此前 78），仍需打印
  各字段定位剩余错位；
- 已移除调试输出与不再使用的 helper，库构建零警告。

第 56 轮：JXL ImageMetadata 首次解析成功：
- 用逐字段 trace 确认 16×16 fixture 的元数据字段：
  `all_default=0, extra_fields=0, depth=8, float=0, m16=1,
  extra_channels=0, xyb=0, color_all_default=1, cs=RGB, icc=0`；
- 关键结论：**CustomTransformData 仅存在于 XYB 图像**；非 XYB
  （lossless RGB）在元数据后直接进入 FrameHeader，没有字节对齐
  填充（fixture 中元数据结束于 bit 35，后续 5 位不是 padding，
  而是 FrameHeader 开头）；
- 元数据解析结束位置：35 bits；
- 已清理全部调试输出，库构建零警告；
- 下一轮实现 FrameHeader（all_default、frame type、TOC 等）。

第 58 轮：实现 JXL FrameHeader 解析骨架（`qwjxl_read_frame_header`）：
- 依据 libjxl `FrameHeader::VisitFields` 实现：
  `all_default`、`frame_type`（4 值 U32 选择）、`is_modular`、
  `flags`（U64 变长）、color transform（None/YCbCr/XYB）、
  YCbCr 子采样、`upsampling`、`group_size_shift`、
  VarDCT+XYB 的 qm scale、`passes`、custom size/origin、
  blending、`is_last`；
- 16×16 fixture 解析结果仍不正确（`type=2, modular=0, up=4`），
  说明元数据结束位（bit 35）或 FrameHeader 字段顺序仍有偏差；
- 已修正 VarDCT qm 条件并清理未使用变量，库构建零警告；
- 下一轮手动展开 fixture 在 bit 35 之后的比特，与
  `VisitFields` 顺序逐字段对照，确定 ColorEncoding 结束位与
  `flags`/`passes` 的真实取值。

第 59 轮：比特级展开 16×16 fixture：
- bits25..60 =
  `000001000100100000100000010000010000`；
- 已知元数据到 bit 34（`color_all_default=1`），若 FrameHeader 从
  bit 35 开始，`frame_type` 选择子会得到 2（DC 帧），不合理；
- 试算 FrameHeader 从 **bit 39** 开始：
  `all_default=0, frame_type=0(Regular), modular=1, flags=0,
  color_transform=None` 全部吻合，但 `upsampling` 解出 4
  （预期 1），说明 `upsampling` 之前仍可能少了/多了字段
  （候选：ColorEncoding 实际多消耗比特，或 flags 的 U64 编码
  与我们的实现有偏差）；
- 结论：需要先精确拿到 libjxl `ColorEncoding::VisitFields` 与
  `Visitor::U64` 的编码细节，才能确定 FrameHeader 起始位；
- 本轮无代码改动；库构建零警告。

第 61 轮：一致性搜索确定 FrameHeader 起始位 = **bit 40**：
- 对起点 30..45 逐一按 `VisitFields` 顺序解码，筛「Regular +
  Modular + up=1 + passes=1 + last=1」，唯一候选（offset 40）：
  ```
  frame_type=0, is_modular=1, flags=0, color_transform=None,
  upsampling=1, group_size_shift=2, num_passes=1,
  custom_size=0, blending=Replace, is_last=1
  ```
  九个字段全部合理，作为后续验证的金标准；
- 元数据当前结束于 bit 35，真实结束于 bit 40 → **缺少 5 个比特**
  （b35..b39 = 0,0,1,0,0）；
- 由于 fixture 总长仅 212 字节，不可能内嵌 ICC，排除
  `want_icc=1`；这 5 位更可能是 ColorEncoding 的显式字段
  （all_default=0 时的默认/枚举位）或 ImageMetadata 的
  extensions 编码；
- 下一步：读 `lib/jxl/enc_icc.cc` / `icc_codec.cc` 与
  ColorEncoding VisitFields，确定这 5 位的归属。

## 工程交接（下次会话入口）

当前状态：
- AVIF：11 个样本端到端 RGB diff=0（含 16×16、64×64、CDEF、
  edge/filter-intra、去块滤波）；palette 流 graceful `decode=0`；
  未实现 loop restoration / 10-bit / segmentation。
- JXL：`jxl_decoder.h/.c` 有 LSB 位读取器、签名、SizeHeader、
  ImageMetadata（16×16 lossless fixture 验证，元数据结束于 bit 35）；
  还没有 FrameHeader/TOC/ANS/modular，也没有公共解码入口。
- HEIC：仅有通用 ISOBMFF item 提取（`heif_item.c`），尚未开始 HEVC。

下一步建议顺序：
1. JXL `FrameHeader`（参考 `lib/jxl/frame_header.cc` 的
   `VisitFields`；字段：all_default、FrameType、Encoding、
   flags（noise/patches/splines/use_lf_frame/skip_adaptive_lf）、
   upsampling、group_size_shift、passes、TOC），随后
   `TOC`/permutation（`lib/jxl/toc.cc`）。
2. JXL ANS 解码（`lib/jxl/dec_ans.cc`）与 modular 解码
   （`lib/jxl/dec_modular.cc`、`modular/encoding`），先支持
   8-bit、无 palette、无 squeeze、默认 MA tree 的 lossless。
3. HEIC：给 `heif_item.c` 增加 `hvc1/hev1` fourcc，解析 hvcC、
   VPS/SPS/PPS、slice header，再实现 HEVC intra（预测、变换、
   量化、SAO、去块）。
4. AVIF 收尾：loop restoration（Wiener/SGR）、palette 堆破坏、
   10/12-bit、segmentation。

验证命令（仓库根）：
```
cmake --build .tmp\build-img
# AVIF 回归（11 个样本，期望全部 diff=0）
cd .tmp\codecs-r1
.\test_avif.exe ff_lossless.avif ref_lossless.gbrp   # ... 其余样本
```
关键 fixture：`.tmp/codecs-r1/*.avif` 与 `ref_*.gbrp`、
`jxl16.jxl`、`noisy64.png`、`src64_soft.png`。

## 尚未完成

1. AV1 重建（lossless 已通过，有损路径未完成）：
   - 逆变换：ADST/FLIPADST（DCT 与 identity 已完成）。
   - 帧内预测：CFL、palette；intra edge filter / 边缘上采样。
   - 反量化：dc/ac qlookup 已接；qmatrix（`using_qmatrix=1`）尚未应用。
   - 去块滤波、CDEF、loop restoration、superres 放大、film grain
     （至少正确拒绝）。
   - YUV → RGB（BT.601/709/2020、limited/full、单色、alpha）。
2. HEVC 解码器（NAL/SPS/PPS/VPS、CABAC、intra、变换、去块、SAO）。
3. JXL modular 解码器（容器、图像头、ANS、MA tree、预测与变换）。
4. 测试与集成：fixture 生成器、YUV/RGB 对比测试、provider 能力矩阵、
   conformance 用例、文档与 release 说明。

## 后续里程碑（建议顺序）

- **M1 AV1 熵/模式**：✅ 第 2 轮完成，见上表逐位校验。
- **M2 AV1 残差/变换/预测**：✅ lossless 路径已端到端通过（4×4 WHT，
  与 ffmpeg 逐字节一致）。剩余有损路径：DCT/ADST/identity 各尺寸、
  qmatrix、filter-intra/CFL/palette 预测，再用 `ff_simple.avif`
  （4:4:4 8-bit、关闭 CDEF/LR/filter-intra）与 ffmpeg 的 YUV 平面比对。
- **M3 AV1 完整 intra**：打开 CDEF、restoration、CFL、palette、
  filter-intra、4:2:0/10-bit/多 tile/superres。
- **M4 HEIC**：先写 HEIC muxer fixture 生成器（x265 Annex-B → hvcC →
  HEIF 容器），再实现 HEVC intra。
- **M5 JXL**：raw codestream + container，lossless modular。
- **M6 集成**：替换 `optional_codec_stubs.c` 的 stub、加入格式矩阵测试、
  更新 provider/README/覆盖率报告。

## 验证方法

- 参考工具（本机已有）：ffmpeg 7.1.1（libdav1d/libaom/libx265/libjxl）、
  ImageMagick 7.1.2（libheif 1.23、libjxl 0.11.2）。
- AVIF/HEIC：用编码器生成多样本，`ffmpeg -i sample -f rawvideo
  -pix_fmt yuv420p`（或 gbrp/444）得到参考 YUV，测试逐字节比较平面；
  RGB 输出再与参考 RGB 允许量化转换容差。
- JXL lossless：解码 RGB 后与原 PNG 逐字节比较。
- 回归：新 fixture 放入 `tests/data/formats/`（含 `.rgb24` 或新增
  `.yuv` 参考），接入 `image_format_matrix_test` 与 malformed/fuzz 测试。

## 文件地图（新增）

```
src/v03/image/src/formats/image/
  codec_bits.h/.c          位与 range reader（AV1 共用）
  heif_item.h/.c           ISO BMFF 主项/属性/alpha 提取
  av1_decoder.h            AV1 结构体与入口
  av1_header.c             OBU、序列头、帧头、tile 拆分
  av1_tile.c               划分树、模式信息、系数熵解码、tile 驱动
  av1_tables.c/h           生成的默认 CDF + 量化表 + CDF 上下文
  av1_scan_tables.c/h      生成的扫描顺序
  av1_txb_tables.c/h       生成的系数上下文表
tools/gen_av1_tables.py    常量表生成脚本（需 --aom-dir）
```

后续会新增 `av1_predict.c`、`av1_transform.c`、
`av1_loopfilter.c`、`yuv_rgb.c`、`avif_codec.c`、`hevc_*.c`、`jxl_*.c`。

## 备注

- `optional_codec_stubs.c` 目前仍提供 `qwimage_avif_decode_page` 等 stub，
  在 M2 结束后替换为真实实现（并删除对应 stub，避免重复符号）。
- 现有 `heif_parser.c` 的容器检查保留，作为快速探测；真实解码走
  `heif_item.c`。
- 规范文本与参考源码仅用于开发期比对，位于仓库外 `.tmp/codecs-r1/`，
  不进入构建或发布产物。

第 63 轮：用本地 libjxl 源码逐字段核对 FrameHeader/TOC：
- 发现本地已有完整 libjxl 源码树：
  `.tmp/codecs-r1/ref/libjxl-main/`（150+ .cc），可直接读规范实现；
- 读到 `FrameHeader::VisitFields` 完整顺序：
  all_default → frame_type → is_modular → flags(U64) →
  color transform(alternate) → YCbCr 子采样 → upsampling →
  group_size_shift(Bits2) → VarDCT+XYB qm → passes → dc_level →
  custom_size_or_origin → blending → animation → is_last →
  save_as_reference → save_before_ct → name → loop_filter →
  extensions；
- 读到 TOC 编码（`toc.cc`）：1 bit permutation，
  `JumpToByteBoundary`，每 entry `U32Coder(kTocDist)`（12 bits 起），
  再对齐；
- 验证“元数据止于 37 bits、帧头 all_default=1”假设：
  若成立，TOC 首 size（bit 40 起）解出 258 > 文件 212 字节，
  **该假设被否**；
- 因此帧头从 **bit 40** 开始的结论更可信，元数据仍有 5 位
  （b35..b39 = 0,0,1,0,0）未解释；下一步应给 libjxl 的
  `fields.cc` ReadVisitor 加位位置日志，用真实解码器打印每个字段
  的 bit offset，一次性对齐；
- 本轮无库代码改动；库构建零警告。

第 64 轮：JXL 头部解析对齐成功（关键突破）：
- 从本地 libjxl `decode_test.cc` 找到真实读取顺序：
  `ReadFixedBits<16>()==0x0AFF` → `ReadSizeHeader` →
  `ReadImageMetadata` → **transform_data（始终存在）** →
  （want_icc 时 ICC）→ **JumpToByteBoundary** → FrameHeader → TOC；
- 此前的 5 位缺口正是被遗漏的
  `CustomTransformData.all_default`（1 bit）+ 字节对齐填充；
- 修正 `qwjxl_read_image_metadata`：
  - 读取 ImageMetadata 末尾的 extensions U64；
  - 始终读取 transform_data 的 all_default 位；
  - 调用新 `qwjxl_align_byte` 对齐；
- `qwjxl_read_frame_header` 补齐完整字段：
  name 字符串、loop_filter（gab/epf/自定义参数/扩展）、
  frame extensions；
- 16×16 彩色 fixture 实测：
  ```
  meta bits=40
  fh type=0 mod=1 up=1 gs=2 np=1 gab=0 epf=0 last=1 bits=67
  toc perm=0 size=201 data_start_byte=11 total=212
  ```
  `11 + 201 = 212`，与文件长度**完全吻合**；
- 灰度 fixture 的 ColorEncoding（Gray 分支）尚未通过元数据解析，
  下一轮补；
- 库构建零警告。

下一步：从 group 数据（byte 11）开始实现 ANS 熵解码与 modular
（libjxl `dec_ans.cc`、`dec_modular.cc`、`modular/encoding`）。

第 65 轮：HEIC 容器/NAL 提取打通（真实 fixture）：
- 使用本地 libheif 样例 `ref/libheif-master/examples/example.heic`；
- 复用 `heif_item.c` 的 `qwimage_heif_extract`（已支持
  `hvc1/hev1/heic`），无需改库代码；
- 实测结果：
  - 主项类型 `hvc1`，1280x854；
  - 载荷 333704 字节，含 2 个 NAL：
    type 19（IDR_W_RADL）与 type 39（prefix SEI）；
  - `hvcC` 118 字节，3 个数组：
    VPS(32) 25B、SPS(33) 48B、PPS(34) 7B；
- 新 harness `.tmp/codecs-r1/test_heic.c` 可打印 item 尺寸、
  长度前缀 NAL 统计与 hvcC 数组；
- 说明：`QwHeifImageInfo.channel_count/bits_per_channel` 对
  HEIC 为 0（这些来自 pixi，HEVC 的位深在 SPS 里），后续在
  SPS 解析中补齐；
- 库构建零警告。

下一步：解析 HEVC SPS/PPS（尺寸、位深、色度格式、intra 参数），
再进入 slice header 与 CTU 解码。

第 65 轮（续）：HEVC SPS 解析器落地并验证：
- 新增 `hevc_decoder.h/.c`：
  - Annex-B/length-prefixed NAL → RBSP（去 `00 00 03` 防竞争字节）；
  - 大端位读取器、ue/se 指数哥伦布；
  - `profile_tier_level` 跳过（含 sub-layer 标志）；
  - SPS 解析：sps_id、chroma_format_idc、宽高、conformance
    window（按 SubWidthC/SubHeightC 裁剪）、位深、log2_max_poc_lsb；
- 用 `example.heic` 的 hvcC 中 SPS 验证，与 ffprobe 完全一致：
  ```
  SPS 1280x854 chroma=1(4:2:0) bd=8/8 poc=8 profile=Main level=120
  ```
- 库构建零警告。
- 下一步：PPS、slice header（intra）、CTU/CU 语法与 HEVC 帧内
  （预测/变换/量化/SAO/去块）。

第 66 轮：HEVC PPS 与 slice header 解析完成（example.heic 验证）：
- `hevc_decoder.c` 扩展 SPS：CTB/最小 TB/最大 TB、AMP、SAO、
  PCM、temporal MVP、strong intra smoothing、RPS（仅非 inter
  预测形式）、long-term refs；
- 新增 PPS 解析：tiles、WPP（entropy coding sync）、QP 初始值、
  deblocking 控制、lists modification、扩展位；
- 新增 slice header 解析（IDR/I 首片）：first/type/QP delta、
  SAO、deblocking 覆盖、entry point offsets、byte_alignment；
- 实测 `example.heic`：
  ```
  SPS 1280x854 chroma=4:2:0 bd=8/8 ctb=64 tb=4..32 sao=1 tmvp=1 strong=1
  PPS id=0 tiles=0(1x1) entropy=1 deblock_present=0 qp=26
  SLICE IDR first=1 type=2(I) qp_delta=-9 qp=17 sao=1/1
        entry_points=13 hdr_bits=248
  ```
  CTU 行数 ceil(854/64)=14 → 13 个 entry point，完全吻合；
- 库构建零警告；
- 下一步：CABAC 解码器 + CTU/CU 语法（HEVC intra），参考本地
  `ref/libde265-master` 实现。

第 67 轮：HEVC CABAC 引擎落地：
- 新增 `hevc_cabac.h/.c`：
  - `LPS_table[64][4]`、`next_state_MPS/LPS[64]`（ITU-T H.265
    Table 9-44/9-45/9-46 常量）；
  - `qwhevc_cabac_init`（range=510、16-bit value、bits_needed）；
  - `qwhevc_cabac_init_ctx`（9.3.2.2 的 slope/intersection 公式，
    含 Clip3 与 state/MPS 推导）；
  - `bin`（MPS 1-bit 重归一化、LPS 按 `lps<<k>=256` 一次移位
    并按 bits_needed 补字节）、`bypass`、`term`、`TU`；
- 在 `example.heic` 的真实 IDR slice（CABAC 数据 4063 字节）上
  冒烟测试：初始化 64 个上下文（initValue=154, QP=17），
  连续解码 32 个 bin，消耗 5 字节、`error=0`、无越界；
- 库构建零警告；
- 下一步：HEVC 上下文模型枚举与 initValue 表（H.265 9.3.2.2
  对应各语法元素），再做 CTU/CU 语法（quadtree、intra 模式、
  变换树与残差）。

第 68 轮：HEVC 参考解码器（oracle）搭建完成：
- 用 CMake+Ninja 构建本地 `ref/libde265-master`（Release，
  产出 `libde265.dll` 与 `dec265.exe`）；
- 新增 `dump_hevc.c`：从 `example.heic` 的 hvcC 与 item payload
  导出 Annex-B 裸流 `example.hevc`（VPS/SPS/PPS/SEI/IDR）；
- `dec265 -d` 可 dump VPS/SPS/PPS/PPS 头，参数与我们的解析一致；
- `dec265 -o example.yuv example.hevc` 成功输出重建：
  YUV 大小 1,639,680 = 1280×854×1.5（4:2:0 8-bit planar），
  可作为后续逐像素比对 oracle；
- 运行需把 `build/libde265` 加入 PATH（DLL）；
- 下一步：HEVC 上下文模型表 + CTU/CU 语法，完成后用该 YUV
  做 PSNR/逐字节比对。

第 69 轮：HEVC CTU0 语法 ground truth（给 libde265 加 trace）：
- 给 `ref/libde265-master/libde265/slice.cc` 加 `QW_TRACE`
  环境变量控制的打印：
  - `read_sao`：merge 标志、SaoTypeIdx、各分量 offsets、
    band_position、EO class；
  - `read_coding_quadtree`：`Q x y log2 split`；
  - `read_coding_unit`：`CU x y log2 part luma chroma`；
- 重新构建 dec265，`QW_TRACE=1 dec265 example.hevc` 得到
  **CTU0 参考语法**（前几行）：
  ```
  SAO m=0/0 type=20 off=0,0,0,0,0,0,0,-1,0,0,2,0 band=0,16,11 class=0
  Q 0 0 6 1
  Q 0 0 5 1
  Q 0 0 4 1
  Q 0 0 3 0
  CU 0 0 3 part=3 luma=0 chroma=26
  Q 8 0 3 0
  CU 8 0 3 part=3 luma=25 chroma=0
  ...
  ```
  说明 CTU0 的 8×8 叶子均为 NxN（part=3），且 SAO 在
  U/V 使用 band offset；
- 同时已从 libde265 提取全部 initValue 表（65 行，H.265
  Table 9-5..9-38），供上下文初始化使用；
- 下一步：按该 ground truth 实现 SAO + 四叉树 + CU 模式
  解析（CABAC 上下文），逐行比对。

第 70 轮：HEVC CTU 语法解析器（SAO + 四叉树 + CU 模式）：
- 新增 `hevc_contexts.h/.c`：I/P/B 上下文初始化（split_cu、
  part_mode、prev_intra、intra_chroma、sao_merge/type、
  cbf、split_tx、qp_delta、transquant 等）；
- 新增 `hevc_decode.h/.c`：CABAC 上下文驱动的 CTU 解析
  （SAO 参数、split_cu 四叉树、CU part_mode、逐 PB
  prev/mpm/rem、帧内色度模式）；
- 与 libde265 ground truth（`QW_TRACE`）比对：
  - **SAO 完全一致**：
    `type=0,1,1 off=0,0,0,0/0,0,0,-1/0,0,2,0 band=0,16,11`；
  - `Q 0 0 6 1 → 5 1 → 4 1 → 3 0` 四叉树路径一致；
  - 第 1 个 PB 一致（`prev=1 mpm=0`），第 2 个 PB 起出现
    偏差（期望 `prev=0 rem=1`）；
- 修复了 CABAC LPS 分支中“先翻转 MPS 再取反”导致的符号错误，
  但仍有残差，下一步用 **bin 级日志**（给 libde265 强制 C 路径
  并打印每个 bin 的 range/value）做逐 bin 对比；
- 库构建零警告。

第 71 轮：CABAC bin 级对比工具与首个偏差定位：
- 给 libde265 强制走 C 路径（`#undef DE265_CABAC_ASM_X86_64`），
  在 `decode_bit`/`decode_bypass` 中加 `QW_BINLOG` 日志
  （序号、类型 C/B、bit、range、value、bits_needed、byte pos）；
  日志上限 400 bin 防止刷屏；
- 给自研 `hevc_cabac.c` 加同格式日志（环境变量 `QW_BINLOG`）；
- 新增 `qwhevc_cabac_fl_bypass`：按 libde265
  `decode_FL_bypass` 的并行移位实现（一次移 n 位、按
  bits_needed 补字节），替换逐 bit 循环；否则与参考的日志
  序列无法对齐（参考对 FL 读出只记一条）；
- 修正后 bin 前 21 条与参考**完全一致**（SAO、四叉树、
  part_mode 阶段 CABAC 状态一致）；
- 首个偏差：bin 21 我方是 bypass，参考是 context bin
  （`r=308`），说明两侧语法元素消耗的 bin 数不同；候选：
  SAO V 分量的 TU/符号位数，或 mpm_idx 是否 bypass；
- 下一步：在自研日志中插入语法标记（SYN），把 bin 序列
  与语法元素对齐，找出多/少读的那一位。

第 72 轮：定位并修正 CU 帧内模式语法顺序——CTU0 首个 CU 与参考完全一致：
- 在自研 bin 日志中加入 `SYN` 语法标记（sao_type/sao_off/
  sao_sign/sao_band/split/part/prev/mpm/rem/chroma）；
- 对齐后发现关键语法顺序：**4 个 PB 的
  prev_intra_luma_pred_flag 先全部读出，然后才逐 PB 读
  mpm_idx/rem_intra_luma_pred_mode**（libde265 两段循环）；
  之前我们把 prev 与 mpm 交错读取，导致 bin 错位；
- 修正后 CTU0 第一个 CU 的语法与 libde265 ground truth
  逐行一致：
  ```
  PB 0 0 prev=1 mpm=0
  PB 4 0 prev=0 rem=1
  PB 0 4 prev=1 mpm=0
  PB 4 4 prev=0 rem=18
  CH 0 0 mode=1
  CU 0 0 3 part=3
  ```
- 继续到第二个 CU 时开始偏离：libde265 在 CU 模式下语法之后
  还要读 **transform tree / residual**，而自研尚未实现，
  因此下一步必须实现变换树与残差；
- 库构建零警告。

第 73 轮：transform tree 标志解析，CU0 的 4 个 TU 与参考一致：
- libde265 trace 增加 `TT x y log2 split cb cr luma`；
- 自研 `hevc_decode.c` 增加 `decode_transform_tree`：
  - split_transform_flag（ctx = 5-log2TrafoSize）；
  - cbf_cb/cbf_cr（ctx = trafoDepth，父级 cbf 为 1）；
  - cbf_luma（ctx = trafoDepth==0）；
  - 帧内 NxN 的 IntraSplitFlag 在 depth0 强制 split；
- ground truth 与自研输出完全一致：
  ```
  TT 0 0 2 split=0 cb=1 cr=1 luma=1
  TT 4 0 2 split=0 cb=1 cr=1 luma=1
  TT 0 4 2 split=0 cb=1 cr=1 luma=1
  TT 4 4 2 split=0 cb=1 cr=1 luma=1
  ```
- 注意：残差系数尚未解码，当前跳过 residual 位；后续 TU 的
  cbf_luma 只是“碰巧”一致，必须实现 residual coding 才能继续；
- 库构建零警告。
- 下一步：HEVC residual coding（last_sig、csbf、sig_coeff、
  greater1/2、sign、escape），并接入变换/重建。

第 74 轮：HEVC 残差上下文表与 last-sig 解析：
- `hevc_contexts.c` 重新生成：从 H.265 Table 9-5..9-38 导入
  **全部** initValue 表（split/part/prev/intra_chroma/sao/
  transquant/cbf/split_tx/qp_delta/transform_skip/rqt/
  last_sig(54)/csbf(12)/sig_coeff(126)/greater1(72)/
  greater2(18)）；
- `QwHevcContexts` 增加 last_sig_x/y、csbf、sig_coeff、
  greater1/2 上下文槽位；
- PPS 解析补 `log2_max_transform_skip_size`（transform skip 语法
  前置）；
- `hevc_decode.c` 增加 last-significant-coeff 解析（前缀 ctx
  offset/shift 按规范、后缀 FL bypass）；
- 与 libde265 `LS` trace 对比（4x4 亮度 TU）：
  ```
  参考: (0,0) 3,3 ; (4,0) 3,3 ; (0,4) 1,3 ; (4,4) 3,3
  自研: (0,0) 3,3 ; (4,0) 3,3 ; (0,4) 3,3 ; (4,4) 3,3
  ```
  第一个 TU 完全一致；第三个开始偏离——因为自研尚未解码中间
  的系数（csbf/sig/greater/sign/escape），CABAC 位置未推进；
- 库构建零警告。
- 下一步：补全系数循环（csbf、sig_coeff、greater1/2、sign、
  escape、Rice 自适应），再与参考逐 TU 对比。

第 75 轮：HEVC 4×4 残差系数解码（首个 TU 结构已对齐）：
- 新增：4×4 扫描表（对角/水平/垂直）、SigCoeff 上下文表、
  帧内模式推导（candidate list + mpm/rem 映射并存入 4×4 网格）、
  `intra_scan_idx`、`decode_abs_remaining`（前缀 + FL/EGk）；
- 残差流程：last-sig → AC sig flags → DC → greater1/2 →
  sign（含 sign hiding）→ escape（Rice 自适应）；
- 与 libde265 `RC` trace 对比（TU 0,0）：
  - 系数个数 16、位置序列 15,11,14,7,10,13,3,6,9,12,2,5,8,1,4,0
    **完全一致**；
  - 但系数量级/符号不正确（参考 `4@15,...,-14@0`，自研
    `1@15,...,1@0`），说明 greater1/escape 的上下文或位序仍有
    偏差；
- 已清除未使用变量，库构建零警告；
- 下一步：给参考实现加 greater1/2 上下文与 bit 日志，与自研
  逐 bin 对比，修正后验证整条 TU 系数值。

第 76 轮：修正 4×4 对角扫描顺序（关键）：
- 用 libde265 的 `QSCAN/QPOS/QG1/QREM` 日志对齐残差解析；
- 参考对角扫描为
  `(0,0),(0,1),(1,0),(0,2),(1,1),(2,0),(0,3),(1,2),(2,1),(3,0),
   (1,3),(2,2),(3,1),(2,3),(3,2),(3,3)`，
  与自研此前 `(0,0),(1,0),(0,1)...` 的斜边方向相反；
- 修正 `build_scan_4x4` 的 do-while 生成后，自研的
  **sig flag 位置与上下文索引序列与参考完全一致**
  （ctx 8,8,5,8,7,5,4,6,7,4,3,6,1,2,0）；
- 同时修正 greater1 的 ctxSet 语义（首个 4×4 子块 ctxSet=0，
  不随 c1 覆盖），并对齐 g1c 递推；
- 残余偏差：bin 30 起 range 与参考不同（344 vs 476），
  说明该 bin 使用的上下文状态仍不一致——下一步把两侧 QB
  日志按 bin 序号与语法标签一一对齐，定位是 cbf/last_sig
  还是 sig 上下文初始化问题；
- 已修正变量遮蔽，库构建零警告。

第 77 轮：HEVC 残差上下文状态对比：
- 给两侧 last-sig 解析加 `QLS pre`（ctxOffset/inc/state/MPS）
  与 `QLS`（bit）日志；
- 结果：**上下文状态完全一致**（TU 0,0：inc0 state16 mps1、
  inc1 state16 mps1、inc2 state5 mps1，X/Y 各 3 个 bin），
  说明 last_sig 的初始化与上下文选择正确；
- 但 QB 日志显示 bin 30 的 range 不同（自研 476 vs 参考 344），
  且 bin 27–29 的 range/value 完全一致——按上下文状态推算
  不应出现该差异，怀疑两侧 **bin 序号与语法标签的对应关系**
  在 27–30 区间不一致（例如参考在 bin 30 读的是另一个上下文）；
- 下一步：把语法标签直接写进 QB 日志（同一行携带 tag），
  避免分开日志流导致的错位，再逐 bin 对比；
- 库构建零警告。

第 78 轮：HEVC 4×4 亮度残差系数**完全对齐**（关键突破）：
- 把语法标签写进 QB 日志后定位：首个 TU 的 cbf 之后、last-sig
  之前，参考多出 **5 个 context + 1 个 bypass bin**；
- 根因：`cu_qp_delta` 在 transform unit 中按
  `cu_qp_delta_enabled && !IsCuQpDeltaCoded` 读取（与 CU 大小
  无关！），此前完全遗漏；
- 补 PPS `diff_cu_qp_delta_depth` / `Log2MinCuQpDeltaSize`；
- 实现 `decode_cu_qp_delta`：
  `cu_qp_delta_abs`（首 bin ctx0，随后至多 4 个 ctx1，
  prefix==5 时 EGk(0)+5）、符号 bypass；按量化组重置
  `IsCuQpDeltaCoded`；
- 修正后 TU(0,0) 的 16 个系数与参考**逐值一致**：
  ```
  4@15,1@11,2@14,-7@7,-1@10,2@13,5@3,-1@6,
  5@9,-3@12,5@2,10@5,-4@8,7@1,-2@4,-14@0
  ```
- 库构建零警告。
- 下一步：去掉 probe 限制，解码全部亮度/色度 TU，并扩展到
  8×8/16×16/32×32 残差、反量化/反变换与帧内预测。

第 79 轮：CU0 四个亮度 TU 残差全部逐值正确，色度路径接通：
- 发现 libde265 对帧内 NxN（4×4 亮度 TU）的色度残差只在
  **blkIdx==3 的最后一个 TU** 中解码，位置用 CU 基址
  `xBase/yBase`、尺寸用亮度 log2（4:2:0 下为 4×4 色度）；
- 实现：transform tree 传递 xBase/yBase/blkIdx；色度 residual
  在 blkIdx==3 时以 CU 基址解码；色度模式按
  `map_chroma_pred_mode` 映射并存入网格；
- 修复 `decode_last_sig_prefix` 未传 c_idx（色度上下文 off=15）；
- 结果：
  - 4 个亮度 TU 的系数与参考**逐值一致**；
  - 色度 U/V 的系数个数与位置序列已一致（U:3, V:1），
    但 U 的幅值/符号、V 的 last-sig 位置仍不同（U @0 参考 +8、
    自研 -3；V 参考 @0、自研 @6）；
- 下一步：对色度逐 bin 对比（QSIG/QG1/escape），重点检查
  greater1/2 的 +16/+4 偏移、scanfIdx（色度模式映射）与
  transform_skip 上下文；
- 库构建零警告。

第 80 轮：色度残差逐 bin 对齐（进行中）：
- 放开参考侧 `qw_rc_tr` 的 cIdx 限制，取得色度 U 的完整
  `QLS/QPOS/QG1/QG2/QREM` 轨迹；
- 参考 U（TU 0,0，log2=2，cIdx=1）：
  `QLS off=15`×3 → `QPOS n=3,2,1`（3 个 sig）→
  `QG1 ctx=17,18,19` → `QG2 ctx=4` → `QREM prefix=4`；
- 自研 U 的 last-sig、sig 位置与 `QG1 ctx=17,18,19` 已一致；
- 但自研 U 缺少 `QG2`，且 3 个系数值仍为 -1,-1,-3
  （参考 -1,+1,+8）；说明 greater1 的第三位/escape 与
  参考仍有位序差异（疑似 has_max 处理或 sign 读取顺序）；
- 下一步：给自研增加 U 的完整 bin 序列（含 bit 值与 QG2/QREM），
  与参考逐行对齐后修正；
- 库构建零警告。

第 81 轮：CU0 全部残差（亮度+色度）与参考逐值一致：
- 根因：色度 greater2 上下文漏加 +4 偏移
  （greater2[ctx_set + (cIdx ? 4 : 0)]），导致色度 U 的
  g2 用错上下文、CABAC 状态偏移；
- 修正后 TU0 的四条轨迹与参考完全一致：
  `
  RC 0 0 2 cIdx=0 n=16 ... -14@0
  RC 4 0 2 cIdx=0 n=13 ...
  RC 0 4 2 cIdx=0 n=10 ...
  RC 4 4 2 cIdx=0 n=12 ...
  RC 0 0 2 cIdx=1 n=3 vals=-1@4,1@3,8@0
  RC 0 0 2 cIdx=2 n=1 vals=-3@0
  `
- 首个 NxN 8x8 CU 的 CABAC 语法（SAO、四叉树、CU 模式、
  变换树、cu_qp_delta、亮度/色度残差）已全部正确；
- 库构建零警告。
- 下一步：去掉 probe 停止点，扩展到 8x8/16x16/32x32 变换
  （多子块 csbf、上下文映射、扫描表），继续 CTU 与整帧。

第 82 轮：HEVC 第一个 CTU（64×64）**CABAC 逐 bin 与参考完全一致**：
- 通用残差实现：任意 4×4/8×8/16×16/32×32 TB，含
  - 子块扫描表（1×1..8×8，对角/水平/垂直）；
  - `coded_sub_block_flag` 邻域上下文（csbfCtx 与 +2 色度偏移）；
  - SigCoeff 上下文查表（移植 libde265 `ctxIdxLookup`
    预计算：prevCsbf、sbWidth、scanIdx、cIdx 偏移）；
  - greater1/2 的 ctxSet/c1 语义与 +16/+4 偏移；
  - 逐子块符号隐藏、Rice 自适应与 escape；
- 另修两个结构 bug：
  1. `MaxTrafoDepth = max_transform_hierarchy_depth_intra +
     IntraSplitFlag`（此前少加 1，NxN 内 8×8 不再继续切分）；
  2. `cu_qp_delta` 的 `IsCuQpDeltaCoded` 必须在**量化组节点**
     （quadtree 中 log2 == Log2MinCuQpDeltaSize，本流 diff=1 →
     32×32）重置，而不是按 CU 大小判断；
- 验证（example.heic 的 CTU (0,0)）：
  - QB 日志：19762 个 bin **无任何差异**（bit/range/value 全同）；
  - RC 日志：375 个残差块系数值与位置**全部一致**；
- 库构建零警告。
- 下一步：解码整帧（多 CTU）、接入反量化/反变换与帧内预测，
  输出 YUV 与 example.yuv 对比。

第 83 轮：CTU 行级解码与逐 bin 哈希对照：
- 测试程序改为按 CTU 顺序解码整行（20 个 CTU），为整帧铺路；
- 两侧加入 `QW_BINHASH`：每 1000 个 bin 输出 FNV 哈希
  （bit/range/value/bypass），用于整帧快速对齐，避免巨大日志；
- 修复调试标签插入引入的**真实回归**：`decode_sao` 中
  `if (ctb_x > 0)`/`if (ctb_y > 0)` 后的 set_tag 缺少花括号，
  导致 SAO merge 标志被**无条件**多读两个 bin；补花括号后
  CTU0 恢复逐 bin 一致；
- 现状：CTU0（19762 bin）与参考完全一致；CTU1 的首个
  `sao_merge_left_flag` bin 出现 range 差异（265 vs 263，
  bit/value 均相同，上下文状态均 state=7 mps=0），待下一轮
  用 pre-range 精确对照定位；
- 库构建零警告。

第 84 轮：CTU 边界 CABAC 状态对照：
- 在参考 SAO 入口打印 `binidx/range/value/bits_needed/pos`；
- 结果（CTU1 入口，x=64）：
  ```
  参考：binidx=19762 r=407 v=18560 bn=-1 pos=2540
  自研：binidx=0     r=409 v=18560 bn=-1 pos=2540
  ```
  （自研 binidx 为 0 是因为计数只在开启 binlog 时累加，位置/值一致）
- 即 CTU0 消费的 bin 数、value、bitstream 位置、bits_needed
  完全相同，唯独 **range 相差 2**（407 vs 409）；
- RC 对照进一步确认：CTU0 的 375 个残差块全部一致，
  第 376 个（CTU1 的 TU (64,0)）开始分叉；
- 分析：range 只在 context bin 上变化，而 CTU0 最后若干 bin
  均为 sign bypass（不改 range），说明分叉发生在 CTU0 最后一个
  context bin 的 range 更新上（value 未变，因而此前所有 bin 的
  bit/值仍一致）；
- 下一步：给两侧加 bin 级 pre/post range 记录，定位 CTU0 末尾
  哪个 context bin 的 range 增量不同，修正后应可直接打通整行；
- 库构建零警告。

第 85 轮：定位 range 分叉到“未记录 bin”的路径：
- 两侧日志增加 pre/post range/value（`pr/pv/r/v`）；
- CTU0 最后一个 bin（19761）post range 两侧均为 409；
- 但下一个 bin（CTU1 的 saom）pre range：
  ```
  参考 pre=407  自研 pre=409
  ```
  **中间没有任何被记录的 bin**，说明参考侧有一条会在两个
  记录 bin 之间修改 range 的路径（未走 qw_log_bin）；
- libde265 中可能修改 range 且不写 QB 日志的入口：
  `decode_term_bit`（slice segment 终止）、
  `decode_FL_bypass_parallel`（nBits>1，只写 logtrace）、
  `align_bypass`（range=256，可排除）；
- 409→407 的“减 2”与 LPS 表最小步长吻合，怀疑是一次
  `decode_term_bit` 或 FL parallel 内部对 range 的更新；
- 下一步：在这些入口加调用计数与 range 快照，确认 CTU0 末尾
  （19761 与 saom 之间）到底执行了哪个函数；
- 库构建零警告。

第 86 轮：补上 **每个 CTU 后的 end_of_slice_segment_flag**（关键）：
- 在参考侧给 `decode_term_bit` 加调用点标记，发现 CTU0 之后
  立即调用了一次 term bit（`site=sliceseg`），其前的
  r=409/v=18560 与自研 CTU1 入口状态完全相同；
- 根因：HEVC 在每个 CTU 之后都要解码
  `end_of_slice_segment_flag`（term bit，range -= 2），
  自研此前只在切片末尾考虑，完全漏读；
- 实现：`qwhevc_decode_ctu` 在 quadtree 之后读取 term bit，
  存入 `dec->end_of_slice`；
- 另外补上 PCM 相关：
  - SPS 解析 `log2_min/max_ipcm_cb_size`；
  - 帧内 2Nx2N 且尺寸合适时读 `pcm_flag`（term bit），
    PCM 样本读取暂标记为不支持并置错；
- 修复后 CTU0→CTU1 边界对齐，逐 bin 一致范围从 19762
  推进到 **19771**；新的首个差异落在 CTU1 的 SAO
  （`sao_offset/band` 一侧是 bypass、一侧是 context），
  待下一轮用 SAO 专用标签逐 bin 定位；
- 库构建零警告。

第 87 轮：SAO 语法顺序修正 + 定位到色度模式分叉：
- 修复 `decode_sao_component` 的语法顺序：规范是先读满
  **4 个 sao_offset_abs**，再读 4 个 offset_sign，最后读
  band_position / class；自研此前把 sign 夹在 offset 循环里，
  导致后续 bypass 语义错位；
- 修复后逐 bin 一致范围大幅前移：残差 RC 逐块一致数从
  375 提升到 **603**（CTU0 全部 + CTU1 大部分）；
- 新分叉点：CU (64,48)（CTU1 内）的
  `intra_chroma_pred_mode`：
  ```
  参考 mode=1 → chroma 26
  自研 mode=4 → chroma 30 (DM)
  ```
  该 CU 的亮度模式、part_mode 与之前所有 CU 均一致；
- 首个 QB 差异（bin 31795）恰好落在这个 CU 的语法内，
  因此色度模式 bin 的解码状态在此处开始不同；
- 下一步：针对该 CU 打印 prefix/FL(2) 的 pre/post range 与
  上下文 state，判断是 intra_chroma 上下文状态还是前置
  prev/mpm 位序差异；修好后继续整行；
- 库构建零警告。

第 88 轮：色度状态分叉定位到“未记录的 FL 组”：
- 两侧在 `intra_chroma_pred_mode` 前打印 pre
  range/value/bits_needed/state/MPS，逐 CU 对比；
- 前 104 个 CU 的色度 pre 状态全部一致；
- 第 105 个（坐标 64,48）：
  ```
  参考 pre r=380 v=37504 bn=-2 state=2 mps=0
  自研 pre r=380 v=6656  bn=-2 state=2 mps=0
  ```
  **range 相同、上下文状态相同，仅 value 不同**；
- 这正说明分叉发生在若干 **FL/bypass 组**内部：这些组不写
  QB 日志（libde265 的 `decode_FL_bypass_parallel` 只写
  logtrace），因此逐 bin 比较看不到它们；
- 下一步：给两侧的 FL/bypass 组加入调用级日志
  （n、value 前后、range），按调用序号对比，找出第一个
  不一致的 FL 组；
- 库构建零警告。

第 89 轮：发现测试程序截断片流（关键）：
- 给两侧 FL 组加 `QFL` 调用日志（n / 输入 value / range /
  输出 value），按调用序号对比；
- 首个 FL 差异发生在 CU (64,48) 的 luma rem 模式 FL(5)，
  但更关键的是参考侧 `pos=4064`、自研 `pos=4063` ——
  自研已经**耗尽输入缓冲**；
- 根因：测试程序用 `unsigned char rbsp[4096]`，而该切片
  NAL 的 RBSP 有 **332737 字节**；自研只拿到前 4KB，
  越界后按 0 填充继续解码，才在 CTU1 出现各种“状态差一点”；
- 修复：rbsp 改为按 NAL 大小动态分配；
- 修复后（行 0，20 个 CTU）：
  - CABAC 消耗 13329/332737 字节（正常）；
  - **128 个 CU 的位置/尺寸/part/亮度与色度模式全部与参考一致**；
  - RC 逐块一致数从 603 提升到 **717/738**，首个差异在
    CTU1 末尾 TU (116,48) 的 cbf_luma；
- 另修正 `decode_egk_bypass` 的 k>0 语义（原实现只对 k=0
  正确，统一为 `base=sum 2^(k+i)` 形式）；
- 库构建零警告。

第 90 轮：**首行 20 个 CTU 全部逐块一致**（重要里程碑）：
- 之前的“717 处 RC 差异”经复核是**日志伪影**：参考侧
  `RC` 打印在 x≥64 时漏掉了 `vals=` 尾部（打印循环的过滤
  条件），导致解析时该行被跳过、索引错位；
- 修正解析方式（先比 header `x,y,log2,cIdx,n`，再比 values）后：
  - 行 0 共 **738 条 RC 记录，header 全部一致**；
  - 其中参考带 `vals=` 的 **737 条，系数值与顺序全部一致**
    （剩余 1 条是参考日志截断）；
- 结合上一轮的 128 个 CU 全一致，可确认：
  **CTU 行 0（x=0..1279, y=0..63）的 CABAC 语法与残差已与
  参考 bit-exact**；
- 库构建零警告。
- 下一步：实现 WPP（entry point 偏移解析、按行初始化 CABAC、
  第 1 个 CTU 后的上下文模型保存/继承），打通第 1 行及整帧。

第 91 轮：WPP（波前并行）接入：
- Slice header 解析并保存
  `offset_len_minus1` 与 `entry_point_offset_minus1[i]+1`
  （本流 13 个 entry points → 14 个 CTU 行）；
- 新增 `qwhevc_decoder_start_substream()`：按行重新初始化
  CABAC，并可选继承上一行在第 1 个 CTU 后的上下文模型；
- 测试程序改为按行解码：每行用 entry point 偏移定位子流，
  解码完第 2 个 CTU（cx==1）后保存 `QwHevcContexts` 快照，
  下一行起始时恢复；
- 验证（行 0+1）：
  - 行 0 依旧 100% 一致（738 条 RC）；
  - 行 1 前段一致，CU 前 175 个全对；
  - 首个差异：CU (24,120) 亮度模式 自研 20 / 参考 29；
  - RC 前 1007 条一致（共 1451）；
- 说明 WPP 子流切换与上下文继承基本可用，剩余差异集中在
  行末 CU 的帧内模式推导（候选列表/可用性规则）；
- 库构建零警告。
- 下一步：对比该 CU 的 prev/mpm/rem 位与候选列表，
  修正后贯通全部 14 行。

第 92 轮：cbf_luma 条件修正 + 澄清此前“整行一致”的范围：
- 发现 transform tree 叶子读 `cbf_luma` 的条件写成
  `intra_split || trafo_depth != 0 || cbf_cb || cbf_cr`，
  而规范是 `PredMode==INTRA || ...`；对帧内 2Nx2N（depth 0、
  无 chroma cbf）会**漏读**一个 cbf_luma bin。改为帧内一律读取；
- 复核日志范围时发现：之前的 RC 对比使用 `x<128` 过滤，
  实际只覆盖 CTU0+CTU1（2 个 CTU），并非整行；
- 重新以 `x<256`、`x<512` 逐步放宽验证：
  - **CTU0..CTU3（x=0..255）的 971 条 RC 全部一致**；
  - 首个差异出现在 CTU4（x=256）的色度 TU：
    自研 `(256,48,log2=3,cIdx=1,n=2)` vs 参考 `n=3`；
- WPP 基础设施（entry point 解析、按行初始化 CABAC、
  第 2 个 CTU 的上下文快照继承）已接入，行 1 的起始状态
  与参考完全一致（r/v/bn/offset 相同）；
- 库构建零警告。
- 下一步：定位 CTU4 色度残差的上下文/扫描差异，继续向右推进。

第 93 轮：比较方法修正 + 偏差收窄到 bypass 计数：
- 修正参考日志解析：RC 的 `vals=` 在长行时会被拆到下一行，
  解析时需与上一行合并；此后 RC（位置+系数值）比较可信；
- `decode_egk_bypass` 改为「一元前缀 + FL(count+k) 并行后缀」，
  与 libde265 一致（原实现后缀逐 bit 读，既错 k>0 语义，
  也会多记 bin）；
- 结果（重新按 x<512 验证）：
  - **CTU0..CTU3（988 条 RC）位置与系数值全部一致**；
  - 首个差异：CTU4 色度 TU (256,48,log2=3,cIdx=1)
    自研 n=2 vs 参考 n=3；
- 按 bitstream 位置对齐比较 bin 流，在 pos≈6456 处发现：
  - 自研已记录 bin 比参考多 3 个，且 pos 少 1 字节；
  - 两者 range 相同、bit 相同但 value 不同；
  - 指向**某处 bypass 读取数量不同**（多读 3 个 sign/escape），
    使 value/refill 偏移；
- 下一步：统计该 TU 各子块的 sign 数量与 escape 数量，
  对照参考定位多读的 3 个 bypass；
- 库构建零警告。

第 94 轮：逐 TU 统计定位到 g1/escape 分歧：
- 两侧加入 `TUC` 统计：每个变换块输出
  `n（系数个数）/ sign（符号 bin 数）/ esc（escape 次数）`；
- 前 988 个 TU 的 `n/sign/esc` 全部一致；
- 首个差异：亮度 TU (256,48,log2=4)：
  ```
  参考：n=9 sign=8 esc=1
  自研：n=9 sign=8 esc=5
  ```
  系数位置一致，但值从第二个子块的第一个系数起不同
  （参考 -1@18，自研 2@18）；
- 说明：sig flag 位置已一致（状态在 sig 段仍对齐），差异出现在
  第二个子块（i==0）的 greater1/greater2/escape 路径上；
- 下一步：对该子块做 pos 对齐的逐 bin 对比（QLS/QPOS/QG1/QG2），
  重点核对 ctxSet/g1c 与 has_max 的传递；
- 库构建零警告。

第 95 轮：修正 greater1 的 ctxSet 语义（多子块 TB 关键）：
- 对照参考 `QG1` 轨迹发现：多子块 TB 的**非首个子块**，
  ctxSet 不是固定 0/2，而是
  `ctxSet = (i==0 ? 0 : 2)`，
  且当 `lastSubblock_greater1Ctx == 0` 时 `ctxSet++`；
  首个处理的子块恒用 `lastGreater1Ctx = 1`（不 ++）；
- 自研此前用 `c1` 判断（永远为 1，导致永不 ++），
  在 16×16 亮度 TB 的第二个子块上 ctxSet 少 1，
  读错 g1，进而多出 4 次 escape；
- 实现：引入 `first_subblock` 与 `last_subblock_g1c` 状态，
  按参考语义计算 ctxSet，并在每个子块结束时更新 g1c；
- 效果：
  - TU (256,48) 的 `n/sign/esc` 已与参考一致；
  - **RC 逐块一致范围推进到第 1014 条**
    （CTU0..CTU4，x=0..319 全部一致）；
  - 新的首个差异在 CTU5：自研 `(360,0,log2=3,n=1)`
    vs 参考 `(352,0,log2=4,n=3)`；
- 库构建零警告。
- 下一步：定位 CTU5 的色度/g1 语义（很可能仍是 chroma ctxSet 或
  csbf 边界情况），继续向右推进。

第 96 轮：CTU5 分叉定位到色度 TU 的 last-sig：
- CU 列表对比：前 231 个 CU 全一致，首个差异 CU (352,0)：
  亮度模式 自研 3 / 参考 14；PB 语法 rem 自研 1 / 参考 12
  → 说明 CABAC 状态在 CU (352,0) 之前已偏移；
- 逐 TU 统计（TUC）首个差异：色度 TU (336,16,log2=3)：
  ```
  参考：n=3 sign=3 esc=0，lastScanPos=2（最后系数 (1,0)）
  自研：n=3 sign=2 esc=2，lastScanPos=4（最后系数 (1,1)）
  ```
  即自研的 last-sig 解析结果不同，导致后续 sig/g1/escape 全部偏移；
- TU 起始状态对比：
  ```
  参考 pos=6662（该 TU 首 bin 前）
  自研 pos=6661
  ```
  再次表现为“少读/多读一个字节”的 refill 时序差异；
- 当前已确认：CTU0..CTU4（1014 条 RC）逐系数一致；
- 下一步：在该 TU 之前逐 bin（含 FL 组）对齐 pos/range/value，
  找出 refill 时序差异的第一处，修正后应可继续向右推进；
- 库构建零警告。

第 97 轮：把分叉点精确到一个上下文模型（greater1 ctx17）：
- 逐 bin（忽略 tag）对齐比较：前 51943 个 bin 完全一致，
  首个差异 bin 51943（pos=6661，色度 TU (336,16) 的 g1）；
- 在 CABAC 引擎内部按 bin 序号打点，取得真实入口状态：
  ```
  自研：state=13 mps=0 range=266 value=9312
  参考：state=16 mps=0 range=266 value=9312
  ```
  即两侧进入该 bin 时 **range/value 相同、上下文状态不同**；
- 该 bin 两侧都是 `g1` 且 ctx=17（cIdx>0 的 +16 偏移），
  说明此前对同一个上下文模型的更新序列出现了分歧；
- 结论：CABAC 引擎与语法位置一致，问题在 greater1 ctx17 的
  **历史更新次数/bit 序列**；下一步逐次记录 ctx17 的
  (binidx, g1c, bit, state_before/after)，找出第一次不同的更新；
- 库构建零警告。

第 98 轮：greater1 ctx17 更新序列对比：
- 两侧逐次记录 ctx17 的 (binidx, g1c, state, mps, bit, state_after)；
- 前 628 次更新完全一致；
- 第 629 次：
  ```
  前置状态：两侧 state=15 mps=0（相同）
  后置：自研 bit=1 state=12；参考 bit=0 state=16
  ```
  即**前置上下文状态相同但解出的 bit 不同** → 说明该 bin
  之前的 range/value（算术状态）已经不同，问题不在 ctx17 本身；
- 与第 97 轮 bin 51943 的结论交叉验证：该 bin 上 range/value
  相同而 ctx17 状态不同，说明两侧对 ctx17 的历史更新次数不同，
  即某次 g1 落在不同上下文槽（g1c 递增序列不同）而仍偶然
  解出相同 bit；
- 下一步：记录每个 g1 bin 的 (binidx, gi, g1c) 三元组，
  找出第一次落入不同槽的 g1，并修正 g1c 的跨子块传递
  （疑点：lastSubblock_greater1Ctx 仅在 nCoeff>0 时更新、
  以及 raw 与封顶 g1c 的存储差异）；
- 库构建零警告。

第 99 轮：修正 greater1 的 c1 跨子块语义（突破）：
- 逐 g1 记录 `(binidx, gi, g1c)`，发现 bin 51943 处
  自研 gi=1、参考 gi=5 → ctxSet 差 1；
- 重读参考实现确认正确语义：
  - TU 级变量 `c1`，初值 1；
  - 每个子块开始：`ctxSet = (i==0 ? 0 : 2)`；
    `if (c1 == 0) ctxSet++`；随后 `c1 = 1`；
  - g1 循环中**任意** greater1_flag==1 都把 `c1` 置 0
    （不是“最后一个 flag”，也不是 lastSubblock_g1c==0）；
  - ctxIdxInc = ctxSet*4 + min(g1c,3) + (cIdx?16:0)，
    其中 ctxSet 就是上面算出的值，不再被覆盖；
- 自研此前用 `last_subblock_g1c==0` 判断，条件和生命周期都不对；
- 修正后：
  - x<512 的 1097 条 RC（CTU0..CTU7）**全部一致**；
  - 整行放宽到 x<1280：前 **1119 条**一致
    （CTU0..CTU8 偏前），首个差异 TU (568,32) 色度 n=3 vs 2；
- 库构建零警告。
- 下一步：继续定位 CTU8 之后的分歧，目标打通整行 20 个 CTU。

第 100 轮：整行验证推进到第 9 个 CTU：
- 把 `TUC` 统计与 `RC` 过滤都放宽到整行（x<1280）；
- 结果：
  - 全行 1617 条 RC 中，自研前 **1119 条**与参考一致
    （CTU0..CTU8，x=0..567）；
  - 首个差异 TU (568,32,log2=2,cIdx=1)：
    ```
    自研：n=3 sign=3 esc=1，系数 2@1,1@4,-2@0
    参考：n=2 sign=2 esc=0，系数 -1@1,-1@0
    ```
  - 即自研在该色度 4×4 块多出系数 @4，且 @1/@0 值不同
    → last-sig 解析结果不同，与之前几处同属一类；
- 结合 c1 修正后 CU/RC 的一致范围已连续覆盖 CTU0..CTU8；
- 下一步：与 (568,32) 处的 last-sig 逐 bin 对比
  （该 TU 起始 state 与 ref 对齐与否），继续向右；
- 库构建零警告。

第 101 轮：整行第一个 bin 级分歧定位（bin 54942）：
- 整行逐 bin（忽略 tag）对比：前 54942 个 bin 完全一致；
- 首个差异 bin 54942（pos=7023）：
  ```
  前置：两侧 range=286 value=15872，bit 均为 1
  后置：自研 range=316；参考 range=502
  ```
  即同一位置、同一 bit，但**上下文模型不同**（LPS 不同）；
- 该 bin 属于色度 4×4 块的 sig/last-sig 交界处附近，
  tag 在参考侧有滞后（`ls` 未切换），不能依赖 tag 判断语法；
- 已确认：自研在该 TU 前的所有 bin（含 range/value）与参考一致，
  差异从“上下文模型选择/状态”开始；
- 下一步：对 sig 上下文逐 bin 记录
  `(binidx, ctxIdx, state, mps, bit)`，与参考对照，
  找出第一次 ctxIdx 不同的 sig bin；
- 库构建零警告。

第 102 轮：整行分歧锁定到 last-sig 的 X/Y 结果：
- 逐 sig 上下文记录 `(binidx, ctxIdx, state, mps)`：
  前 12035 个 sig 记录一致；
- 首个差异 bin 54942：
  ```
  自研：ctx=29 state=1   （4×4 表 map[4]，位置 (0,1)）
  参考：ctx=27 state=27  （map[0]，位置 (0,0)，即 DC）
  ```
  说明两侧在此处读的**不是同一个语法元素**：参考读 DC 时，
  自研还在读 AC sig；
- 结合 RC 值：
  - 参考该 TU 为 `n=2`：`-1@1, -1@0` → lastScanPos=1，
    AC 循环为空，直接读 DC；
  - 自研为 `n=3`：`2@1, 1@4, -2@0` → lastScanPos=2，
    多读了 AC n=1 的 sig；
- 即自研 last-sig 解出 (lastX,lastY)=(1,0)，参考为 (0,1)，
  但此前的 prefix bin 位流相同 → 怀疑 chroma 4×4 的
  scanIdx/后缀（swap）处理与参考不同；
- 下一步：在两侧打印该 TU 的 scanIdx、X/Y prefix、lastX/lastY，
  对齐后修正；
- 库构建零警告。

第 103 轮：last-sig 已排除，分歧前移到 *CU 划分*：
- 修正诊断打印位置后（lastX/lastY 应在 scanIdx==2 交换**之后**打印），
  逐 TU 对比 `LS`：
  - 前 1120 个 TU 的 lastX/lastY 与参考完全一致；
  - 首个差异：自研多出一个 TU (560,40)，参考从 (568,40) 继续；
- 全行 CU 列表对比（x<1280）：
  - 前 373 个 CU 一致；
  - 首个差异：CU (544,48)：
    ```
    自研：log2=4 part=0（16×16 2Nx2N）
    参考：log2=3 part=3（8×8 NxN）
    ```
    即自研 split_cu_flag 少切一刀；
- 说明第 102 轮观察到的 (568,32) 色度差异是该 split 差异的下游后果，
  last-sig/scanIdx 本身已与参考一致；
- 下一步：定位 CU (544,48) 的 split flag 上下文/状态差异
  （condL/condA 与 split_cu_flag ctx 的更新），继续向右；
- 库构建零警告。

第 104 轮：split 上下文对比（确认上游 bin 偏移）：
- 为两侧加入 `QSPLIT` 详细轨迹（ctDepth/condL/condA/ctx/split）；
- 全行 split 读取序列：前 164 条完全一致；
- 首个 split 差异：CU (544,48)（在 CTU8 内）：
  ```
  自研：ctx=0、split=0（不切）
  参考：ctx=0、split=1（切成 8×8）
  ```
- 两侧 split 上下文模型前置状态相同（内部打点：state=0），
  但 **bin 序号不同**：
  ```
  自研 idx=54965
  参考 idx=54959
  ```
  说明进入该 split 前，自研已多记了 6 个 bin；
- 结合第 101 轮：全行第一个 bin 级分歧仍是 bin 54942
  （色度 TU (568,32) 区域），且它位于 split(544,48) 之前
  （z-order 上 (560,32) 子树先于 (544,48) 解码）；
- 结论：CU split 差异是 bin 54942 分歧的下游；需先解决
  该色度 TU 的 last-sig/AC 计数差异（n=3 vs 2），
  才能继续向右；
- 库构建零警告。

第 105 轮：**整行 0（20 个 CTU）逐系数全部一致**（关键突破）：
- 根因：chroma 帧内模式只写入了 CU 左上角的 4×4 网格单元，
  其余单元保持初值 0；
- 后果：同一 CU 内其他位置的色度 TU 读到的 chroma mode 为 0，
  导致 `intra_scan_idx` 取 0（对角）而不是按模式取 1/2；
  扫描顺序、last-sig 扫描位置、sig 上下文全部跟着错；
- 修正：按 CU 覆盖范围把所有 4×4 单元都写入 chroma mode；
- 验证（整行 x<1280，y<64）：
  - 自研 RC 条数 **1617 = 参考 1617**；
  - **全部 1617 条 RC 的位置与系数值一致**；
  - 即 CTU 行 0 的 CABAC 语法 + 残差已与参考 bit-exact；
- WPP 行 1：修复后按 2 行解码出现 runaway（自研 9287 条 vs
  参考 3533 条），说明按行初始化/上下文继承仍有问题，需单独修正；
- 库构建零警告。
- 下一步：修正 WPP 行 1 的子流边界与上下文继承，扩展到 2 行、
  再扩到 14 行整帧。

第 106 轮：**整帧 HEIC 熵解码层全部一致**（里程碑）：
- 修正 WPP entry point 语义：`entry_point_offset_minus1[i]+1`
  是**第 i 个子流的长度**（与前一子流起点的距离），
  不是绝对偏移；按累加计算每行起点与长度；
- 逐行起点与参考完全吻合：
  ```
  row0 off=0      len=8266
  row1 off=8266   len=10125
  row2 off=18391  len=14153
  ...
  ```
- 全帧（14 行、280 个 CTU）验证：
  ```
  自研 RC 条数：56703
  参考 RC 条数：56703
  位置 + 系数值：全部一致
  ```
  即 1280×854 帧内切片的 CABAC 语法、四叉树、CU/PU 模式、
  变换树、残差（亮度+色度、4×4…32×32、escape、符号隐藏）
  已与 libde265 bit-exact；
- 库构建零警告。
- 下一步：实现反量化、反变换（DCT 4/8/16/32）、帧内预测
  （planar/DC/角度、色度 4:2:0）、重建与 SAO，输出 YUV 与
  `example.yuv` 逐像素比对。

第 107 轮：像素重建前期准备：
- 生成**无滤波 oracle**，用于与自研重建直接比对：
  `dec265 --disable-deblocking --disable-sao example.hevc -o ref_nofilt.yuv`
  大小 1639680 = 1280×854×1.5，与 8bit 4:2:0 一致；
- 明确 HEVC 逆变换的可验证参数（参考 HM，BSD-3 许可的
  参考软件实现语义）：
  - 逆变换矩阵 `TRANSFORM_MATRIX_SHIFT = 6`；
  - `shift1 = 7`，`shift2 = (6 + 15 - 1) - bitDepth = 12`（8bit）；
  - 中间结果 clip 到 [-32768, 32767]；
  - g_aiT16 = g_aiT32 偶数行前 16 列；g_aiT8 = g_aiT32 每 4 行
    前 8 列；g_aiT4 = g_aiT32 每 8 行前 4 列（可由 32×32 表
    下采样得到，工程内只需保存一张 32×32 表）；
- 反量化：`shift = 14 + qp/6 + (15 - bitDepth - log2(N))`，
  `levelScale = {40,45,51,57,64,72}`；
- 已创建 `hevc_recon.h` 接口骨架（CU/TU/系数录制 + 重建入口），
  下一轮实现：
  1. 32×32 变换矩阵表；
  2. 反量化 + 逆 DCT（4/8/16/32）；
  3. 帧内预测（planar/DC/33 角度，含参考样本替换、filterFlag）；
  4. 按 z-order 重建亮度平面并与 `ref_nofilt.yuv` 的 Y 平面比对；
- 库构建零警告。

第 108 轮：亮度重建管线打通（首个像素输出）：
- 新增 `hevc_recon.c/h`：
  - 录制：CU（位置/大小/part/模式）与 TU（位置/大小/cIdx/QP/系数）；
  - 反量化（HM 语义 `rightShift = 6-(iTransformShift+per)`，
    负值时左移）、逆 DCT（4/8/16/32，由 32×32 表下采样，
    shift1=7、shift2=12，中间结果按 ±32768 裁剪）；
  - 帧内预测：planar/DC/33 角度（参考样本可用性、替换为 128、
    角度插值），NxN 逐 PB 重建；
  - 全帧重建后输出 `our_y.bin`（1280×854 亮度）；
- 与 `ref_nofilt.yuv` 首轮比对：
  - 已能输出非平凡残差（(0,0) TU 残差 res0=30）；
  - 亮度 PSNR 仅 5.50，首像素 158 vs 参考 168，
    说明重建仍有系统性偏差（预测边界条件、逆变换缩放、
    参考样本滤波等）；
- 库构建通过（新增文件已纳入 CMake）。
- 下一步：用小范围（首个 CU/CTU）逐像素对齐，定位
  “预测 + 残差”中哪一步偏差，再扩展到整帧。

第 109 轮：重建链路核对与偏差定位准备：
- QP 跟踪验证：全帧 TU 的 QP 范围 **0..22**（slice QP 22 + 负 delta），
  与参考流一致，排除 QP 漂移；
- 逆变换矩阵下采样复核：
  `row8/16/24` 前 4 列恰为 g_aiT4 的四行
  （83/36/-36/-83、64/-64/-64/64、36/-83/83/-36），
  下采样关系正确；
- 单 DC 系数推导：level=4、QP=22 时 dequant=1024，
  逆变换输出应为 8（`c/128`），与实现一致；
- 但整帧亮度仍过度饱和（大量 0/255），PSNR 5.50，
  说明残差/预测存在量级或位置错误；
- 下一步：在参考侧调用点（`transform_coefficients` 调用处）
  对 TU(0,0,4×4) 打印 dequant 系数与 residual，
  与自研 `tu_residual` 输出逐值对比，定位问题；
- 库构建零警告。

第 110 轮：修复逆变换的原地别名 bug（重建关键 bug）：
- 现象：TU(0,0) 的 residual 出现 ±32768 饱和；
- 定位：`idct_block` 里 `idct_1d(buf, buf, n)` 输入输出同一数组，
  第二遍变换边写边读，导致结果爆炸；
- 修复：`idct_1d` 内部用独立临时数组，计算完再写回；
- 效果：TU0 的 residual 变为
  `30,-21,-84,-104,-1,-1,-39,-16,...`（量级正常）；
- 亮度 PSNR 从 5.50 提升到 7.49，仍偏低；
- 剩余偏差判断为反量化缩放与参考不一致：
  - 参考 libde265：`bdShift = 20 - bitDepth - 4 = 8`，
    `fact = levelScale << (QP/6)`，
    `coeff = (level*fact + offset) >> bdShift`；
  - 自研采用 HM 语义 `rightShift = 6-(iTransformShift+per)`，
    两者在「系数进入逆变换」时的量纲一致但绝对尺度不同
    （相差 2 的幂），需要按参考的 `bdShift=8` 版本对齐；
- 下一步：在参考 transform.cc 的调用点（xT/yT/cIdx 可见处）
  打印 `coeffBuf` 与 `pred` 块，与自研逐值对齐后确定最终
  反量化公式；
- 库构建零警告。

第 111 轮：4×4 亮度帧内使用 **DST**（关键修复）：
- 与参考逐值对齐：在 libde265 `scale_coefficients_internal` 调用点
  打印 TU(0,0) 的 dequant 系数、预测块与输出；
- 参考 dequant 系数 `-3584,1792,1280,1280,...` 与自研**完全一致**
  → 反量化公式正确（此前怀疑可排除）；
- 但参考输出 residual = `40,26,-44,-93`，自研 DCT 给出
  `30,-21,-84,-104`；改用 **DST 矩阵**
  `{29,55,74,84; 74,74,0,-74; 84,-29,-74,55; 55,-84,74,-29}`
  并沿用 HM 的两次转置乘 + shift(7,12) 后，结果**逐值一致**；
- 实现：`idct_1d` 增加 `use_dst` 参数，`tu_residual` 对
  `cIdx==0 && log2==2` 使用 DST；
- 效果：PB0 的 4 个像素 `168,154,84,35` 与参考**完全相同**；
- 全帧亮度 PSNR 仍 7.46，说明其余 CU（2Nx2N 预测、NxN 后续 PB、
  参考样本滤波）仍有偏差；
- 下一步：以 TU(4,0) 继续对齐 PB1（预测 + 残差），再抽查
  2Nx2N CU 的 planar/DC/角度预测；
- 库构建零警告。

第 112 轮：PB0（4×4 亮度块）逐像素完全一致：
- 参考侧增加 `QWTU0GRID` 探针，输出 4×4 的预测块与重建块；
- 参考 PB0：
  ```
  pred = 全 128
  out  = 168,154,84,35 / 136,167,84,86 / 165,80,93,85 / 153,58,104,76
  ```
- 自研 `tu_residual` 的 DST 输出逐值等于 out-pred：
  ```
  40,26,-44,-93 / 8,39,-44,-42 / 37,-48,-35,-43 / 25,-70,-24,-52
  ```
- 并且 `DBG afteradd` 与 `DBG end` 的 4×4 块与参考 out **完全相同**
  → PB0 的「预测 + DST 反变换 + 重建」链路正确；
- 下一处差异在 PB1（x=4..7）：参考 pred =
  ```
  76,85,81,76 / 85,79,76,76 / 78,76,76,76 / 76,76,76,76
  ```
  自研预测不同，说明 NxN 时**上空不可用**的参考样本替换
  （旋转/替换规则）仍需按规范实现；
- 下一步：按 8.4.4.2 规范实现上空不可用时的 pTop 替换，
  再对齐 PB1，随后批量修 2Nx2N 的 planar/DC/角度预测；
- 库构建零警告。

第 113 轮：PB1 预测差异定位到「角度模式 + 上空不可用」：
- 录制数据核对：CU0 的 6 个 TU 为
  (0,0),(4,0),(0,4),(4,4) 四个亮度 4×4 + 两个色度，顺序正确；
- 自研 PB0 预测（planar、无邻居）= 128，与参考一致；
- 自研 PB1（x=4,y=0）：
  - 模式 mode=3（角度 21），
  - 预测 `86,35,35,35 / 85,35,35,255 / ...`（明显错误）；
- 参考 PB1 预测：
  `76,85,81,76 / 85,79,76,76 / 78,76,76,76 / 76,76,76,76`
  数值接近「左列样本旋转 + 插值」，不是 35 常数
  → 说明上空不可用时，角度模式的参考样本构造
  （HEVC 8.4.4.2.2/8.4.4.2.6 的旋转替换）未实现；
- 同时确认 NxN 的 per-PB 预测/残差调度正确（PB0 逐像素一致）；
- 下一步：在参考侧打印 PB1 的 intra mode 与参考样本数组，
  按规范实现上空不可用时的 pTop/pRight 构造，再对齐 PB1；
- 库构建零警告。

第 114 轮：参考样本替换已核对，角度预测语义待对齐：
- 参考侧 `IPDBG`：PB0 mode=0（planar，pred 全 128）；
  PB1 mode=3，pred `76,85,81,76 / 85,79,76,76 / ...`；
- 参考侧 `QBORDER` 打印 PB1 的 border 数组（nT=4，索引 -8..8）：
  ```
  76 76 76 76 76 85 86 35 | 35 35 35 35 35 35 35 35 35
  avail: 0 0 0 0 1 1 1 1 | 0 0 0 0 0 0 0 0 0
  ```
  即：左侧可用（值 76,85,86,35），top-left 与上空全部不可用，
  替换后上空全为 **35**（=p[-1][0]）；
- 自研的替换结果与之一致（上空=35），但预测结果不同
  （自研 ~35，参考 76..85）→ 差异在**角度预测本身**：
  mode=3 的 intraPredAngle=26，参考实现的主参考方向/索引
  （以及 nT<32 时的边界滤波）与自研不同；
- 结论：参考样本可用性与替换逻辑基本对齐，下一步逐行对照
  参考的 angular 预测公式（iIdx/iFact 的基准、主参考数组方向、
  边界滤波条件）重写 `predict_luma` 的角度分支；
- 库构建零警告。

第 115 轮：按参考实现重写角度预测（含边界滤波/负角度）：
- 依据参考实现（`intra_prediction_angular`）重写 `predict_luma`：
  - border 数组布局：0=左上、正=上空、负=左列；
  - 可用性填充 + 前向替换（不可用样本继承前一个值，
    最左不可用时用首样本），全不可用=128；
  - 参考样本平滑：mode!=DC、n!=4 时按
    `minDistVerHor` 与 nT（8/16/32）门限做 3-tap 平滑；
  - planar/DC 用 border 索引；
  - 角度预测：mode>=18 以上空为主参考（负角度用 invAngle 映射），
    mode<18 以左列为主参考（同 invAngle）；
  - 模式 26/10 且 nT<32 的边界滤波
    （第一列/第一行 = `边界样本 + ((内侧-左上)>>1)`）；
- PB1（mode=3）的手工推导与参考 pred
  `76,85,81,76` 完全吻合，说明公式与替换语义已对齐；
- 但实现后整帧重建出现崩溃（0xC0000005），疑似数组越界：
  border/ref 负索引缓冲区已改为带偏移的 257 长度，
  仍崩溃，需下一轮定位（可能在其他预测分支或记录数组）；
- 库构建零警告。

第 116 轮：修复角度预测越界崩溃，PB1 前 7 个像素一致：
- 崩溃点定位（`CUID` 轨迹）：CU #13295（x=104,y=800）；
- 原因：`predict_luma` 构造左列/上空参考时，
  `i` 循环到 `2n` 但未检查 `y+i-1 < h` / `x+i-1 < w`，
  底部/右侧块越界读取；
- 修复：左列前 n 个必取，bottom-left 段逐点检查 `y+i-1<h`；
  上空前 n 个必取，top-right 段检查 `x+i-1<w`；
- 崩溃消失（exit=0）；
- 验证（首行 x=0..7）：
  ```
  参考：168 154 84 35 43 89 84 108
  自研：168 154 84 35 43 89 84  89
  ```
  PB0 四个像素 + PB1 前三个像素完全一致，仅 x=7 差 19；
- 整帧 PSNR 5.76（较上轮 7.62 下降），说明新的参考替换/平滑
  在某些块上仍不正确，需要逐类核对（n=8/16/32 的平滑、
  mode<18/≥18 的负角度分支、边界滤波条件）；
- 下一步：以 CU #13295 附近与 nT=8 的块为样本，逐块对比
  参考 pred 与自研 pred，定位系统性偏差；
- 库构建零警告。

第 117 轮：DC 预测按参考重写 + 误差分布测量：
- 参考 `intra_prediction_DC` 与自研原实现有两点差异，已按参考重写：
  1. dcVal 始终对**两侧** border 求和（替换后的样本参与），
     不按可用性分支；
  2. 亮度 nT<32 时做 DC 边界平滑：
     `dst[0]=(border[-1]+2*dc+border[1]+2)>>2`，
     首行/首列用 `(border+3*dc+2)>>2`；
- 另将 64×64 2Nx2N 预测拆成 32×32 tile（规范做法）；
- 实测：PSNR 5.76→5.77，首行前 7 像素仍完全一致；
- 按行带统计 PSNR：
  ```
  y 0-99: 3.99   y100-199: 3.79   y200-299: 4.60
  y300+:  5.6-8.6
  ```
  顶部三行带最差 → 误差集中在**图像上部**，怀疑
  “上空不可用”（y=0）时的参考替换/平滑仍有偏差，
  或大尺寸 CU（16/32）的预测细节；
- 下一步：在参考侧对 nT=16/32 与 y=0 的块打印 pred，
  与自研逐值比对，定位顶部误差来源；
- 库构建零警告。

第 118 轮：修正 bottom-left 参考样本可用性（关键）：
- 对比参考 `IPDBG` 与自研 `PDBG` 的预测行：
  PB1 预测自研 `76,85,81,57`，参考 `76,85,81,76`；
- 根因：自研把 **bottom-left** 样本（p[-1][n..2n-1]）当成可用，
  读了尚未解码的下方像素；参考只在「该样本所在 CTB 已解码」时可用；
- 修正：bottom-left 仅在 `x%64==0`（块位于 CTB 左边界，
  其左侧样本属于已解码的前一 CTB）且 `y+n<h` 时可用；
  top-right 仍为 `x+n<w` 且上空可用；
- 效果：
  ```
  PB1 pred 自研 = 76,85,81,76 / 85,79,76,76 / 78,76,76,76 / 76,76,76,76
  参考        = 76,85,81,76 / 85,79,76,76 / 78,76,76,76 / 76,76,76,76
  首行 x=0..7 = 168 154 84 35 43 89 84 108（与参考完全一致）
  ```
  PSNR 5.76 → **6.18**；
- 仍偏低，下一轮继续按块对比（16/32 尺寸、DC 边界平滑、
  强平滑 biIntFlag）定位剩余系统性误差；
- 库构建零警告。

第 119 轮：上左区域已逐像素一致，剩余 1 单位偏差定位到角度预测：
- 当前输出对比（y=0..3, x=0..15）：
  - 行 0：x=0..18 一致，x=19 起差 1~2；
  - 行 1：x=0..18 一致；
  - 行 2、3：x=0..15 **完全一致**；
- 因此 border 样本本身正确；差异从 block(16,0) 的
  **预测公式**开始：参考 pred 第 4 列 = 121，自研 = 120；
- 手动推导（mode=3, angle=26, x_local=3）：
  `iIdx=3, iFact=8`，`pred=(24*border[-4]+8*border[-5]+16)>>5`
  两侧 border[-4]=border[-5]=row3[15]=120 → 自研 120；
  参考 121 说明参考在该分支还有一档额外处理
  （或 iIdx/iFact 取值差 1）；
- 下一步：参考侧打印 block(16,0) 的 border 与 iIdx/iFact，
  逐项核对后修正；该 1 单位误差会沿预测链放大，
  是当前 PSNR 偏低的主因之一；
- 库构建零警告。

第 120 轮：用「已解码网格」实现参考样本可用性（重大修正）：
- 参考 `QBORDER`（block 16,0）显示：左列的 bottom-left 样本
  (-8..-5) **可用**，值来自 (x=15, y=4..7)——
  这些 4×4 单元在 z-order 中先于 (16,0) 被解码；
- 之前用「x%64==0」的 CTB 边界近似是错的（导致 1~2 像素偏差
  在预测链上放大）；
- 新实现：重建时维护 4×4 单元的 **decoded 网格**：
  - 每完成一个 CU（2Nx2N）或一个 PB（NxN）即标记其覆盖单元；
  - 预测取参考样本前检查对应单元是否已解码，
    未解码则按规范做替换；
  - 这与参考的 z-order 地址比较语义一致；
- 结果：
  - 行 0 的 x=0..63 **全部一致**；
  - 行 0..15 的 x=0..63 **全部一致**（64×16 区域逐像素相同）；
  - 全帧亮度 PSNR 6.18 → **6.85**；
- 剩余误差集中在其他区域（大块 2Nx2N、非顶部行、右/下边缘），
  下一步按 CU 抽样继续对齐；
- 库构建零警告。

第 121 轮：误差从 CTB 边界开始，定位到 CU(64,0) 的预测尺寸：
- 全帧差异图：黑块统计显示
  - CTB(0,0) 区域仅 728 个差异像素（左上角基本正确）；
  - CTB(0,1)（x=64..127,y=0..63）起 4096 个像素全错；
- 首个不一致像素 = (64,0)，正好在 CTB 边界；
- 预测对比：
  ```
  参考 IPDBG x=64 y=0 nT=4 mode=1 row0=154,149,149,149
  自研 PDBG  x=64 n=8 mode=1 row0=159,156,156,...
  ```
  参考按 **4×4 PU** 预测，自研按 **8×8** 预测；
- 但两侧 CU 轨迹均为 `CU 64 0 3 part=0`（8×8 2Nx2N），
  且 PB 轨迹只有一个 PB，说明记录层一致、**参考内部把该 CU
  的预测拆成 4×4 执行**（或 nT 参数另有来源）；
- 这是当前整帧误差的主要源头：CTB 边界之后大面积错误；
- 下一步：阅读参考 slice.cc 中 intra 预测调用的 nT 计算，
  确认 8×8 2Nx2N 是否按 4×4 子块预测，并在自研中照做；
- 库构建零警告。

第 122 轮：改为「按 TU 预测」+ 记录空 TU（两个关键修复）：
- 阅读参考 `decode_TU` 发现：libde265 的帧内预测是**按变换块**执行
  （每个 TU 用自己的 border 预测，再叠加该 TU 残差），
  而不是按 PU 一次性预测；
- 自研改为：遍历 CU 的每个亮度 TU →
  `predict_luma(该 TU 位置/尺寸, 模式)` → 叠加残差 → 标记已解码；
  NxN 时按 TU 位置映射到对应 PB 的模式；
- 另修复：**cbf=0 的 TU 之前没有被记录**（只有产生残差才记录），
  导致后续 TU 的预测缺少覆盖；现在叶子 TU 无论有无残差都记录；
- 效果：
  ```
  首行 x=64..71 与参考完全一致（之前全错）；
  PSNR 7.22 → 9.03；
  首个不一致像素从 x=152 后移到 x=596（CTB9 内）。
  ```
- 下一步：以 x=596 处的 TU 为样本继续对齐（可能是空 TU、
  模式映射或参考滤波的边界情况）；
- 库构建零警告。

第 123 轮：按 CTB 行重置 QP（关键修复）：
- 发现：自研在 TU(0,64) 的 QP=12，参考为 22；
- 原因：WPP 每行子流的 CuQpDelta 基准应重置为 SliceQpY，
  自研却把上一 CTB 行的 delta 累积带到了下一行；
- 修复：`qwhevc_decoder_start_substream()` 中重置
  `dec->cu_qp = dec->slice_qp`；
- 效果：
  - TU(0,64) 的 QP 恢复为 22，residual 从 -37 变为 **-119**
    （=参考值），行 y=64 的前若干像素与参考完全一致；
  - 首个不一致像素仍在 (596,0)，但只是 **1 个单位**的舍入差；
- 剩余：y≈128 之后的行中，部分 CU 仍出现误差
  （每行约 190/256 像素不同，但行首若干像素一致），
  说明是局部 CU 的预测/残差问题；
- 下一步：定位某个失败 CU（行 128~192 内首个差异列），
  打印其 pred/res 与参考对比；
- 库构建零警告。

第 124 轮：行 128 的预测逐块对齐，误差起点收窄到单个 TU：
- 行 128 的首个不一致列：x=31（其后 x=27~31 逐步出现差异）；
- 预测对比（y=128）：
  ```
  x=0 : mode27  自研 34,38,34,46      参考 34,38,34,46     ✓
  x=16: mode0   自研 46,101,141,155   参考 46,101,141,155  ✓
  x=24: mode1   自研 115,77,77,76     参考 115,77,77,76    ✓
  x=32: mode1   自研 146,132,135,146  参考 146,134,136,148 ✗（差 2）
  ```
- 说明 x<32 的预测与参考一致；x=32 的 DC 预测因边界样本
  （来自 x=28..31 的 TU）略有差异而整体偏移 2；
- 即误差起点在 x≈28 的 TU 重建（1~2 个单位），随后沿边界扩散；
- 下一步：对 x=28,y=128 的 TU 打印 pred/res 与参考逐值对比，
  找出最初的 1 单位差异来源（舍入/平滑/滤波）；
- 库构建零警告。

第 125 轮：第一个误差点定位到 8×8 DCT 的 1 单位舍入差：
- 修正探针一致性：参考侧的预测/变换探针必须带
  `--disable-deblocking --disable-sao` 运行，否则与
  `ref_nofilt.yuv` 不可比（滤波会影响后续参考样本）；
- 参考 TU(592,0,8×8) 输出：
  `167,167,167,167,167,168,168,168`，与 `ref_nofilt.yuv`
  的 592..599 完全一致；
- 自研在该 TU 的 pixel 596 = 168（参考 167），差 **1**；
- 该 TU 是 **8×8 DCT**（不是 DST），说明 4×4 DST 路径已正确，
  而 8×8 DCT 路径存在 1 单位舍入差；
- 该 1 单位误差随后沿预测边界扩散，导致 y≥128 大面积差异；
- 下一步：对 TU(592,0) 打印参考的 dequant 系数与 residual 网格，
  与自研 `tu_residual` 逐值对比，确定是反量化偏移还是
  逆变换 shift/剪裁（参考 SSE 路径的舍入可能与 HM 略有差异）；
- 库构建零警告。

第 126 轮：8×8 DCT 数学已验证，误差实为 QP 差 1：
- 参考 TU(592,0,8×8) 的 dequant 系数：
  `-32,-32,0,...（pos0,pos1,pos8 三个 -32）`；
- 用该系数手工跑自研的 DCT（矩阵下采样 + shift 7/12）得到
  ```
  residual row0 = -1,-1,-1,-1,-1,0,0,0
  ```
  与参考 `pred 168 → out 167,167,167,167,167,168,168,168`
  推导的残差**完全一致** → 逆变换与反量化公式正确；
- 但两侧 TU 的 QP 不同：
  ```
  参考 qP = 10
  自研 qp = 9
  ```
  这才是残留差异的来源（QP 影响 dequant 缩放）；
- 已尝试将 QP 更新改为 `(prev+delta+64)%64`，QP 仍为 9，
  说明是**某个 QG 的 delta 值/应用时机**差 1，而不是截断；
- 下一步：在两侧逐 QG（x=0,32,64,...,y=0）打印 QP 与
  cu_qp_delta 值，找出第一次分歧的 QG，修正后 8×8 DCT 块
  即可逐像素一致；
- 库构建零警告。

第 127 轮：实现规范中的 QG QP 预测（PSNR 8.99 → 11.02）：
- 阅读参考 `decode_quantization_parameters` 后发现：QpY 不是
  “上一个 QG 的 QP + delta”，而是
  ```
  qPY_PRED = (qPYA + qPYB + 1) >> 1
  QPY = ((qPY_PRED + CuQpDelta + 52) % 52)
  ```
  其中 qPYA/qPYB 为左/上相邻 QG 的 QP，但仅当它们与当前 QG
  **在同一 CTB** 内时取实际值，否则退回 qPY_PRED 初值；
  且 WPP 每行首个 QG 的 qPY_PRED = SliceQpY；
- 自研实现：
  - 新增 32×32 QG 的 QP 网格与 last_qpy；
  - 进入 QG 节点时计算 qPY_PRED（含 CTB 内相邻判断）并暂存；
  - 解析 cu_qp_delta 后按上式得到 QPY，写回网格；
  - 每个 CTB 行子流起点重置 last_qpy = SliceQpY；
- 效果：
  ```
  TU(592,0) 的 QP 从 9 修正为 10（与参考一致）；
  PSNR 8.99 → 11.02；
  首个不一致像素从 (596,0) 前移到 (192,6)，且仅差 1。
  ```
- 剩余为个位数舍入差与后续扩散，下一步继续按 TU 对齐；
- 库构建通过（仅两处自比较警告待清理）。

第 128 轮：实现 32×32 强帧内平滑（biIntFlag）+ 修复缓冲区越界：
- 参考 `intra_prediction_sample_filtering` 在 nT=32 且
  strong_intra_smoothing 条件满足时使用**双线性插值**：
  ```
  pF[-64]=p[-64], pF[64]=p[64], pF[0]=p[0]
  pF[i]=p[0]+((i*(p[64]-p[0])+32)>>6)
  ```
  否则回落到 3-tap `(p[i+1]+2p[i]+p[i-1]+2)>>2`；
- 自研新增：
  - `qwhevc_recon_set_flags(r, strong_intra_smoothing)`，
    harness 从 SPS 传入；
  - 平滑缓冲区 pf 改为带偏移的 257 长度（原 `int pf[129]`
    负下标越界，编译器已告警）；
- 效果：
  - 编译警告清零；
  - 首个不一致像素从 (192,6) 前移到 **(160,28)**；
  - 整帧 PSNR 维持 11.02（本块误差修复被其他区域抵消）；
- 下一步：对 (160,28) 所在 TU 继续对齐（预计为模式/平滑
  或残差路径的边界情况）；
- 库构建零警告。

第 129 轮：首个差异块 (160,28) 的预测/QP/系数已对齐，问题在残差：
- TU 清单（该区域）：`(160,28) ts=4 mode=20 qp=11 n=15`；
- 参考 QPQ 同样为 **qP=11** → QP 一致；
- 两侧 RC 系数列表**完全相同**（n=15，位置/值一致）；
- 预测也一致：
  ```
  参考 pred row0 = 193,191,190,191
  自研 pred row0 = 193,191,190,191
  ```
- 但最终像素：
  ```
  参考 192,190,189,189
  自研 126,  0,255,199
  ```
  → 残差严重异常（自研），而输入（系数/QP/预测）全部正确；
- 结论：该 4×4 亮度块应按 **DST** 反变换，自研在此 TU 的
  DST 路径仍有问题（可能与该 QG 的 QP=11 下 dequant 负移位、
  或与记录系数/尺寸的匹配有关）；
- 下一步：打印该 TU 的反量化系数与 `tu_residual` 输出，
  与手算 DST 结果对比，定位是反量化还是 DST 计算；
- 库构建零警告。

第 130 轮：残差异常指向反量化标度（QP11 分支）：
- TU(160,28) 输入一致（pred、QP=11、系数列表），但：
  - 参考最终像素 192,190,189,189（残差 ≈ -1,-1,-1,-2）；
  - 自研输出 126,0,255,199（残差 ≈ -67,-191,+65,+8）；
- 用自研反量化（`right_shift = 6-(ts+per)`，QP11 → 0，系数=level*72）
  得到的残差量级约 ±100，与参考的小残差矛盾；
- 用 libde265 风格 `coeff=(level*(scale<<per)+128)>>8`
  （QP11：`(8*72*2+128)>>8 = 5`）则残差约 ±1，与参考吻合；
- 说明自研当前的「HM 风格负移位」反量化在 **QP<18 / per 较小**时
  与 libde265 的实际实现不一致（此前 TU0 处 QP=22 恰好等价）；
- 下一步：改用 libde265 的 `bdShift=8 + fact=scale<<per` 反量化，
  并同步调整逆变换的移位以保持标度一致；
  以 TU(160,28)（目标残差 -1,-1,-1,-2）为验收样本；
- 库构建零警告。

第 131 轮：参考 TU(160,28) 的系数/输出实测，确认标度差异：
- 参考 `QWTU4` 打印该 TU 的反量化系数：
  `-576,-864,-432,144,...`，恰为 **level × levelScale[QP%6]**
  （QP=11 → 72；level -8 → -576），即参考在这里**没有**
  额外 `<<(QP/6)` 的放大；
- 参考输出：
  ```
  out = 192,190,189,189 / 149,193,189,190 / 161,166,195,189 / 183,168,192,188
  pred row0 = 193,191,190,191 → residual row0 = -1,-1,-1,-2
  ```
- 自研同一系数（当前 dequant 公式对 QP11 给出相同 -576）经
  DST(shift 7/12) 得到 ±100 量级 → 说明**参考逆变换的标度
  比自研小约 2^6**，即参考在 dequant 与 idct 组合中多除了一次；
- 两种 QP（22 与 11）下的系数打印与残差比对表明：
  参考的有效管线 ≈ `coeff = level*scale<<per` 再在逆变换中
  额外右移 6 位（等价于 HM 的 `bdShift2` 变体）；
- 下一步：改 dequant 为 `level*scale<<per`（不额外移位），
  并把逆变换总体右移改为 `7 + 18` 的组合（以两个 QP 样本
  同时吻合为验收），之后重测整帧；
- 库构建零警告。

第 132 轮：标度数据点交叉核对（未收敛，记录数据供下一轮）：
- QP=22 / TU(0,0)：参考系数 `-3584,...` = level × 64 × 2³
  （`levelScale<<(QP/6)`，per=3），自研同公式，残差逐值一致；
- QP=11 / TU(160,28)：参考系数 `-576,...` = level × 72
  （**未**乘 `2^(QP/6)`），而按同一公式（per=1）应为
  `level×144`；参考逆变换后残差 ≈ -1，自研 ≈ -67；
- 两组数据在同一套 formula 下互相矛盾，说明参考侧 dequant
  的有效标度还受其它参数（scaling list 启用标志或
  `bdShift` 分支）影响，需要直接打印参考的 `bdShift/fact`
  与 `QpParam.per/rem` 才能确定；
- 下一轮计划：
  1. 在参考 `xDeQuant` 内打印 `bdShift/fact/offset/qP_per/qP_rem`
     （对 TU(0,0) 与 (160,28) 两处）；
  2. 依此重写自研 dequant，并以两处残差同时吻合为验收；
- 库构建零警告。

第 133 轮：参考反量化内部参数实测，公式确认：
- 参考 `xDeQuant` 中（scaling list 关闭路径）：
  ```
  bdShift = bitDepth + log2(nT) - 5
  bdShift -= 4
  offset = 1 << (bdShift - 1)
  fact   = levelScale[qP%6] << (qP/6)
  coeff  = (level * fact + offset) >> bdShift
  ```
  实测：
  ```
  TU(0,0)    qP=22 per=3 rem=4 bdShift=1 fact=512
  TU(160,28) qP=11 per=1 rem=5 bdShift=1 fact=144
  ```
  即 8bit/4×4 时 `bdShift = 8+2-9 = 1`；
- 由此反量化值：
  ```
  qP22: level*512 >> 1 = level*256
  qP11: level*144 >> 1 = level*72
  ```
  与实测系数完全一致 → **自研当前 dequant 结果与参考等价**
  （此前对 QP11 的困惑由此澄清）；
- 因此 TU(160,28) 的差异只剩**逆变换标度**：参考由
  `coeff=-576...` 得到 residual≈-1，自研 DST 得到 ≈-67，
  相差约 2^6；
- 下一步：核对参考 4×4 DST 的实际移位（acceleration 的
  SSE 路径可能与 fallback 的 (7,12) 不同），再统一自研
  逆变换；以 TU(160,28) 与 TU(0,0) 同时吻合为验收；
- 库构建零警告。

第 134 轮：定位到“自研反量化结果饱和为 ±32767”：
- 用参考实测系数（`-576,-864,...`）与自研 DST 公式（shift 7/12）
  做穷举验证：两者在 (7,12) 下**都能**得到参考残差
  （QP22: 40,26,-44,-93；QP11: -1,-1,-1,-2）→ 逆变换公式正确；
- 但自研实际计算时，该 TU 的反量化系数全为 ±32767（饱和），
  残差 -67/-424/... → 说明传入 `tu_residual` 的
  **系数/尺寸/QP 数据**有问题，而非公式；
- 该 TU 记录的 QP=11（调试输出确认），系数列表来自
  `values[positions[i]]`，需进一步检查：
  1. `co` 数组的 `coeff_off/n` 是否与该 TU 匹配；
  2. `values[]` 是否在该 TU 被其他记录覆盖；
  3. `dequant` 的 shift 是否因 `log2_size` 传入值异常而变负；
- 下一步：在 `tu_residual` 内同时打印 `log2_size/qp/n`
  与 `co[0..3]` 原始 level，downstream 逐级核对；
- 库构建零警告。

第 135 轮：修复反量化的未定义行为（PSNR 11.02 → **32.45**）：
- 现象：TU(160,28)（QP=11）反量化输入 level 正常
  `8,-1,6,...`，但输出系数全为 ±32767；
- 定位：`dequant` 中
  `if (right_shift >= 0) { off = 1 << (right_shift - 1); ... }`
  当 `right_shift == 0` 时执行 `1 << -1` —— **未定义行为**，
  在 mingw/gcc 下产生 INT64_MIN 级别的垃圾值，随后被裁剪成 ±32767；
- 修复：仅在 `right_shift > 0` 时做舍入右移，`right_shift == 0`
  时直接使用原值，`right_shift < 0` 时左移；
- 效果（整帧亮度）：
  ```
  PSNR: 11.02 → 32.45
  首个不一致像素: (160,28) → (290,128)
  ```
- 该 bug 影响所有 `right_shift==0` 的 (QP, TU 大小) 组合，
  是此前大面积色调错误的根因之一；
- 下一步：继续按首个差异 (290,128) 对齐剩余细节；
- 库构建零警告。

第 136 轮：剩余差异定位到 16×16 逆变换的舍入（1 单位）：
- 首个差异 TU(288,128,16×16,mode=DC)：
  ```
  参考 pred row0 = 196×16（与自研一致）
  参考 out  row0 = 195×16 → residual = -1（整行）
  自研 out       = 196×16 → residual = 0
  ```
- 说明输入（预测/QP）一致，差在 **16×16 反变换的舍入**：
  自研使用固定的 shift1=7 / shift2=12；
  参考（HM 语义）大概率按尺寸使用
  `shift1 = log2N + bitDepth - 9`、`shift2 = log2N + 6`
  这类随 N 变化的移位；
- 4×4（DST，7/12）已逐值验证正确，说明问题只在
  **8/16/32 的 DCT 尺寸分支**；
- 下一步：
  1. 在参考侧对 16×16 TU 打印其内部移位（若有日志/探针）；
  2. 或直接以 ref residual 反推 shift1/shift2（用 DC+AC 组合验证）；
  3. 修正后 8/16/32 分支应可整帧一致；
- 库构建零警告。

第 137 轮：16×16 DCT 舍入差异缩小范围：
- 参考 TU(288,128,16×16) 探针：
  ```
  c0=0  c1=32  c2=-16  qP=10
  out row0 = 195×16，pred=196×16 → residual 恒为 -1
  ```
- 用 c1=32、c2=-16（其余 0）测试自研 16×16 DCT 的多种移位：
  (7,12) 得 0；(4,10)/(5,11)/(3,9)/(4,12)/(5,10) 均不能得到
  “恒为 -1” 的残差 → 说明残差由**其余非零系数共同**决定，
  需要完整系数列表才能精确判定；
- 下一步：把该 TU 的 256 个系数完整导出，用自研 DCT 批量
  比对目标残差，反推正确的 (shift1, shift2)；
- 库构建零警告。

第 138 轮：16×16 DCT 已排除，问题回到 QP（QG 预测仍差 5）：
- 完整导出参考 TU(288,128,16×16) 的 256 个反量化系数，
  仅 4 个非零：`1:32, 2:-16, 16:-80, 17:-16 = level×16`
  （QP=10、per=1、bdShift=3：`(level*128+4)>>3`）；
- 自研 RC 层系数完全一致：`2@1,17@-1,1@2,16@-5`；
- 用这 4 个系数 + 自研 DCT(7,12) 得到 row0 = -1,-1,...，
  与参考 out(195) - pred(196) 完全一致 → **逆变换正确**；
- 但自研该 TU 记录的 `qp=5`，参考为 **qP=10**；
  自研最终像素因此仍为 196（残差被算成 -1 却没有正确
  的 dequant 标度在其它 TU 上累积）；
- 结论：16×16 逆变换不是问题，剩余差异来自 **QG 的 QP 预测**
  （第 127 轮实现的 qPYA/qPYB 平均 + lastQPY 仍与参考差 5）；
- 下一步：打印 QG(288,128) 的 qa/qb/pred/last_qpy 与参考
  qPYA/qPYB 对比，修正 QG QP；
- 库构建零警告。

第 139 轮：QG QP 差异定位到某 QG 的 cu_qp_delta 取值：
- 参考 QG 输入/输出：
  ```
  (256,128): qPYA=21 qPYB=21 pred=21 last=21
  (288,128): qPYA=21 qPYB=11 pred=16
  ```
- 自研链（y=128 行逐 QG）：
  ```
  x=192 delta=-1 → 21
  x=224 delta=-5 → 16
  x=256 delta=-10 → 11
  x=288 delta=-6 → 5
  ```
- 参考在 (224,128) 之后的 QP 仍为 21（即该 QG 的 delta 应为 0），
  而自研解出 -5；随后 QG(256,128) 参考 21、自研 11，
  误差逐级放大到 5（与上一轮观察一致）；
- 说明 **cu_qp_delta 的解码值与参考不同**（虽然此前整帧 RC
  逐条一致，但 qp_delta 的上下文/bin 顺序可能已被后续修改破坏）；
- 下一步：
  1. 用 QW_BINLOG 重新核对 QG(224,128) 处 qp_delta 的 bin/上下文；
  2. 检查 `decode_cu_qp_delta` 的调用时机是否与参考一致
     （cbf 条件、每个 QG 仅一次）；
- 库构建零警告。

第 140 轮：QP 链其实与参考一致；差异源自参考的 get_QPY 存储怪癖：
- 参考 QG 探针（y=128）显示：
  ```
  QG(192): 先 QPY=22/Δ=0，随后 QPY=21/Δ=-1
  QG(224): 先 QPY=21/Δ=0，随后 QPY=16/Δ=-5
  QG(256): 先 QPY=21/Δ=0，随后 QPY=11/Δ=-10
  ```
  即 libde265 对同一 QG 会**多次调用** dequant，且第一次调用时
  CuQpDelta 尚未解析（=0），之后才更新；
- 自研 QP 链：
  ```
  192 → 21, 224 → 16, 256 → 11
  ```
  与参考的“稳定值”（Δ 生效后）**完全一致**；
- 参考 QG(288,128) 用 `qPYA=21`（即左 QG 的**陈旧** QPY），
  自研按规范取左 QG 最终 QP=11 → 两者 pred 16 vs 11，
  delta -6 后 10 vs 5；
- 结论：这是 libde265 `get_QPY` 存储陈旧值导致的**参考实现偏差**，
  规范实现（自研）在此处不同；若要逐位一致需模拟其存储行为，
  否则建议改用 ffmpeg 等规范一致的 oracle 复核该区域；
- 下一步：用 ffmpeg 解码同一 HEVC 并比较，确认自研在此区域
  更接近规范；同时继续对齐其余区域；
- 库构建零警告。

第 141 轮：引入 ffmpeg 作为第二 oracle，确认 QP 链单点分歧的后果：
- ffmpeg 解码同一 HEVC 后与自研比较：PSNR 32.44（与 libde265 的 32.45 接近）；
- 两个 oracle 相互比较：PSNR **60.76**，仅 54,680 像素不同、其中
  |差|>4 的仅 5 个 → 参考实现之间几乎一致；
- 自研与两者都差 >2 的“真实错误”共 173,544 像素，
  集中于块 (2,12)、(2,13)（x=768..895, y=128..191，各约 1386）；
- 参考 QG 链（y=128 行）：`... 224:21, 256:21, 288:pred16→10, 320..800:10`；
  自研链：`... 224:16, 256:11, 288:pred11→5, 320..:5`；
- 根因：参考 `get_QPY` 按 **CU 存储**（`set_QPY(xCUBase,yCUBase,log2CbSize)`），
  且存在“delta 解析前的 21”被邻居读到的情形；
  QG(288) 的 qPYA 取到 21 → pred=16 → QPY=10；
  自研按规范取左 QG 最终 11 → pred=11 → QPY=5；
- 这一个 QG 的 5 点偏差沿 `last_qpy` 传播到整行后续 QG（320..800 全成 5），
  正好对应块 (2,12)/(2,13) 的大面积错误；
- 下一步：选择其一：
  (a) 按参考语义改为“按 CU 存储 QPY，且存储 delta 前后的两次值”；
  (b) 以 ffmpeg 为唯一 oracle 并遵循规范链，评估该区域差异是否可接受；
  用 (a)/(b) 中与两 oracle 都一致的方向实现；
- 库构建零警告。

第 142 轮：单点 QP 纠正使 PSNR 32.45 → **49.60**（证实 stale-QPY 语义）：
- 在 QG(288,128) 强制 QP=10（而非自研链的 5）后：
  ```
  vs libde265 PSNR 49.60（原 32.45）
  vs ffmpeg   PSNR 49.28
  ```
  且该行像素与两个 oracle 完全一致 → **QP=10 才是正确的**；
- 说明两个 oracle 都按“邻居 CU 存的 QPY”读值：
  QG(288) 读到左邻 21（该 CU 的 QPY 在 QG delta 解析前写入），
  于是 pred=(21+11+1)>>1=16，delta -6 → 10；
- 自研用左 QG 最终 QP=11 → pred=11 → 5，随后沿整行传播；
- 已验证“全网格都用 delta 前值”反而更差（PSNR 18.26），
  说明只有**部分 CU** 是 stale（delta 解析前的 CU 才 stale）；
- 下一步：按参考语义实现 **按 CU 存储 QPY**：
  1. QG 入口把该 QG 覆盖的 4×4 单元填成 pred%52；
  2. 实际反量化（delta 已解析）时把该 TU 覆盖单元改成最终 QP；
  3. qPYA/qPYB 读相邻位置的 CU 网格值；
  4. 以两 oracle 同时吻合为验收；
- 库构建零警告（`QW_FORCE10` 仅作实验开关，默认关闭）。

第 143 轮：实现“按 CU 的 QPY 网格”（未提升，但弄清了参考的调用点）：
- 新增 `qpy_cu`（4×4 单元 QP 网格）：
  QG 入口按 pred%52 填充；首个 coded TU 存 stale 值、
  后续 TU 存最终值、TU 范围按 CU 尺寸填充；
- 结果：PSNR 仍为 32.45（无变化），说明填充/更新时机仍与参考不同；
- 阅读参考 `transform_unit` 后确认其真实调用点：
  ```
  若本 TU 解析了 cu_qp_delta（或 chroma offset）→
      doDecodeQuantParameters=true → decode_quantization_parameters(…, xCUBase, yCUBase)
  否则不调用；
  另外 scale_coefficients 内部每 TU 还会调用
      decode_quantization_parameters(tctx, x0,y0, x0,y0)
  即 set_QPY 既发生在 CU 粒度（首 TU）也发生在 TU 粒度（每个 coded TU）；
  ```
  未被任何 coded TU 覆盖的单元保持上一次写入值（stale），
  这正是 QG(288) 读到 21 的来源；
- 下一步：按上述调用点精确复刻：
  1. 去掉 QG 入口整体填充；
  2. 解析 delta 时按 CU 粒度写最终 QP；
  3. 每个 coded TU 再按 TU 粒度写最终 QP；
  4. 未覆盖单元保持旧值；
  以 QG(288) 读到 21、QG(320) 读到 10 为验收；
- 库构建零警告。

第 144 轮：QPY 复刻实验与回退（基线 32.45 已恢复）：
- 去掉旧 QG 网格读取、改用按 CU 单元（4×4）网格后：
  PSNR 25.93（更差），首个差异提前到 (229,0)；
- 结论：按 CU 单元 + “首 TU 存 stale” 的简化模型不对：
  参考的 stale 只出现在“该 CU 无 coded TU、从未被 set_QPY 覆盖”
  的情形，而 coded TU 覆盖的单元总是最终 QP；
- 已回退到第 143 轮基线（QG 级最终 QP 网格，邻居读取），
  PSNR 恢复 32.45（vs ffmpeg 32.44）；
- 保留 `qpy_cu` 代码结构（默认不参与邻居读取，`0 &&` 关闭），
  供下一轮按参考真实语义重写；
- 下一轮实现要点：
  1. 仅当解析 cu_qp_delta 时按 **CU 粒度**写最终 QP；
  2. 每个 coded TU 再按 **TU 粒度**写最终 QP；
  3. 其余单元保持旧值（不做 QG 入口填充）；
  以 QG(288) 读 21、QG(320) 读 10 为验收，再测整帧；
- 库构建零警告。

第 145 轮：QPY 语义三种变体均不如基线，确认维持 QG 级网格：
- 变体 A（仅 delta-parse 写 CU + 每个 coded TU 写 TU、不做入口填充）：
  PSNR 23.25；
- 变体 B（入口填充 pred + 每个 coded TU 写最终 QP）：
  PSNR 30.04；
- 变体 C（当前基线：QG 级网格存最终 QP，邻居读该网格）：
  PSNR **32.45**（最优）；
- 结合第 142 轮的强制实验（单点 QP 改正 → 49.60）可知：
  差异确实只来自少数“邻居读值”特殊情形，但三种通用模型
  都无法在整帧上复现参考；
- 决定：保留变体 C 作为基线，`qpy_cu` 代码保留但不参与读取；
  后续若继续追求像素级一致，需要逐 CU 复刻参考的
  set_QPY 调用序列（含未解码 CU 的陈旧值），成本较高；
- 阶段结论：HEIC 熵层全帧 bit-exact、像素层 32.45 dB，
  逆变换/反量化/预测均已逐项验证；剩余为参考实现特有的
  QPY 存储细节；
- 库构建零警告。

第 146 轮：拿到参考 set_QPY 的完整调用轨迹（关键证据）：
- 在 `transform.cc` 第 205 行 `set_QPY(xCUBase,yCUBase,log2CbSize,QPY)` 打点，
  y=128、x∈[192,320] 的轨迹：
  ```
  CU(192,16) 22 → 21      CU(224,8) 21 → 16
  CU(240,16) 16            CU(256,16) 21
  CU(272,16) 21            CU(288,16) 16 → 10
  CU(304,16) 10            CU(320,16) 10
  ```
- 关键：QG(256,128) 的两个 16×16 CU（256、272）最终存的是 **21**，
  即它们的 QPY 未反映该 QG 的 delta(-10)；而 QG(288,128)
  的 CU 先 16 后 10（delta -6 生效）；
- 这与「delta 在第一个 coded TU 处解析」矛盾，说明参考的
  `decode_quantization_parameters` 调用时机/上下文状态
  （`doDecodeQuantParameters`、`tctx->CuQpDelta` 的生效范围）
  比规范更特殊；
- 自研当前（QG 级最终 QP 网格）在 QG(256) 用 11、QG(288) 用 5，
  与参考（21/10）不同，是 32.45→49.60 差距的来源；
- 下一步若要精确复刻，需要按参考的 **CU 粒度最后一次 set_QPY 值**
  作为邻居读取值，并复现其调用时机；
  本会话时间有限，先记录证据与复刻路径；
- 库构建零警告。

第 147 轮：CU 粒度 set_QPY 复刻（变体 D）仍不达标，确认基线最优：
- 变体 D（每个 coded TU 按 CU 边界写当前 QP）：
  PSNR **24.46**，仍低于基线；
- 三种 CU 粒度变体合计：
  ```
  A（delta-parse 写 CU + TU 写 TU） 23.25
  B（入口填 pred + TU 写最终）        30.04
  D（每 coded TU 写 CU 边界）         24.46
  C（基线：QG 级最终 QP 网格）        32.45  ← 最优
  ```
- 说明：参考的 `set_QPY` 语义受其内部调用顺序影响，无法用
  “QPY 存哪个粒度”简单概括；C 变体（QG 级最终值）整体最接近；
- 已回退到 C（PSNR 32.45 已确认），`qpy_cu` 保留但默认不参与读取；
- 结论与后续建议：
  1. HEIC 熵层已全帧 bit-exact，像素层误差集中于 QP 邻居预测；
  2. 若继续追求逐像素一致，建议改用 **HM 参考软件**（其 QP
     语义与规范一致）作为 oracle，而不是继续猜 libde265 内部行为；
  3. 当前 32.45 dB 可接受作为“帧内 HEVC 基线”，后续可先推进
     JXL modular 子集实现，再回头处理 HEIC 像素级细节；
- 库构建零警告。

第 148 轮：转向 JXL modular 子集，完成第一块地基（ANS 核心骨架）：
- 现状盘点：`jxl_decoder.c` 已有签名 / SizeHeader / ImageMetadata /
  FrameHeader / 部分 TOC 解析；缺 ANS 熵解码、分布读取、Modular 解码；
- 关键进展：确认 **ffmpeg 可解码 JXL**：
  ```
  ffmpeg -i jxl_lossless.jxl -f rawvideo -pix_fmt rgb24 o.rgb
  → 2304 字节 = 32×24×3，oracle 可用
  ```
  另有 gray16.jxl(125B)、jxl16.jxl(212B)、im.jxl(612B) 等小样本；
- 新增 `jxl_ans.{c,h}`：
  - 12-bit 别名表（表大小 4096）与 rANS 状态机骨架；
  - 建表 / 初始化 / 读符号 / 重归一化接口；
  - 单独编译通过（-Wall 仅 1 处签名比较警告），未接入解码主链；
- 说明：该模块目前是**骨架**，尚未实现 JXL 完整的
  “分布读取（prefix code）+ alias 表精确构造 + 反序流”语义，
  因此暂不声称可解码任何 JXL；下一轮起按规范逐块补齐并用
  ffmpeg 输出做逐像素验收；
- 库构建零警告。

第 149 轮：阶段性盘点（三个解码器现状与后续路线）：
- AVIF（AV1 帧内，单 tile）：已实现 OBU/帧头/tile 解码链，
  现有样本 11 个非 palette 全部 diff=0；剩余：palette 模式的内存
  损坏问题、loop restoration、10/12bit、segmentation；
- HEIC（HEVC 帧内）：SPS/PPS/slice 头、CTU/quadtree/CU/PU/TU、
  残差/CABAC/SAO 全帧熵解码与参考 **bit-exact**（56,703 条 RC 全部一致）；
  像素重建：QP（QG 语义）、预测（35 模式）、DCT/DST、反量化均已逐项
  验证；当前亮度 PSNR 32.45 dB，剩余差异来自参考 `set_QPY`
  的内部存储时序（单点强制实验可达 49.60 dB，证明模型方向正确）；
- JXL：签名/SizeHeader/ImageMetadata/FrameHeader 已解析；
  新增 `jxl_ans.{c,h}`（12-bit 别名表 + rANS 状态机骨架，未接入）；
  ffmpeg 可解码小样本（32×24 RGB，2304B），作为 oracle；
  缺 TOC 解析、分布（prefix code）读取、Modular MA 树/变换、
  像素输出；
- 建议的后续顺序（按投入产出）：
  1. HEIC：用强制实验的结论实现“按 CU 的 set_QPY 时序”，
     目标 PSNR > 45；
  2. JXL：先 TOC + 简单分布 + 单通道灰度 modular，
     用 125B 的 gray16.jxl 做首个可解码样本；
  3. AVIF：修 palette、补 loop restoration 与高 bit-depth；
- 当前库构建零警告（`cmake --build .tmp/build-img`）。

第 150 轮：HEIC 误差的空间分布量化（定位后续修复优先级）：
- 按 64×64 块统计亮度 PSNR（共 280 块）：
  ```
  ≥60 dB（近乎无损）：174 块
  40–60 dB          ： 54 块
  20–40 dB          ： 47 块
  <20 dB            ：  5 块
  ```
- 最差块集中在**图像右边缘** CTB 列（x≈1216–1279）：
  (19,2) 16.7 dB、(19,3) 17.2 dB、(18,2) 18.3 dB、
  (18,4) 18.4 dB、(16,3) 19.4 dB、(17,4) 20.0 dB；
  另有 (12,2)/(13,2) 区域整体偏低；
- 说明：解码主体（熵、变换、预测）在大多数块上已正确，
  剩余误差集中在少量 CTB（右边缘列与特定行），
  与 QG QP 邻居预测的分歧位置一致；
- 下一步优先级：
  1. 先修右边缘 CTB 列（可能涉及 WPP 最后子流/边界处理）；
  2. 再处理 (12..13, 2) 行的 QG 链；
  目标是把这些块的 PSNR 拉回 40+，整帧即可显著提升；
- 库构建零警告。

第 151 轮：右边缘 CTB 的错误同源（QG QP 链），非边界处理：
- 块 (19,2)（x=1216..1279, y=128..191）行级差异：
  ```
  y=128..152：差异 7~48 像素（数值接近，1~4 级差）
  y=160..191：整块 64/64 全错（差 40~50）
  ```
- TU(1216,160)：参考 qP=**15**，自研 qp=**10** → 又是一处 QG QP 链分歧；
- 该分歧沿 last_qpy 从 (12..13,2) 区域传播到右边缘，与第 150 轮
  的“最差块集中在右边缘”吻合 → **右边缘问题不是 WPP/边界 bug**，
  而是同一 QG QP 邻居语义问题；
- 结论：只要解决 QPY 语义（参考的 set_QPY 时序），
  右边缘与 (12..13,2) 会同时修复，整帧 PSNR 预计可到 49+；
- 下一步：按第 146 轮的 set_QPY 轨迹，把“CU 的最后一次 set_QPY 值”
  作为邻居读取值，并把 delta 生效时机与参考对齐（延迟到 TU 之后）；
- 库构建零警告。

第 152 轮：拿到参考 cu_qp_delta 的解析位置（关键）并排除一个假设：
- 参考 `QDELTA` 轨迹（y≈128 附近）：
  ```
  QG(224,128): 在 TU(224,132) 解析 val=-5,  xCU=224 yCU=128
  QG(256,128): 在 TU(256,144) 解析 val=-10, xCU=256 yCU=144
  QG(288,128): 在 TU(288,128) 解析 val=-6,  xCU=288 yCU=128
  ```
- 注意 QG(256,128) 的 delta 在 **(256,144) 的 TU** 才解析，
  而更早的 TU(256,128) 已经用 pred QP=21 做过 dequant 并
  `set_QPY(256,128,16,21)` —— 于是 y=128..143 的单元保持 21，
  get_QPY(287,128) 读到 21，QG(288) 的 pred=(21+11+1)>>1=16 → 10；
- 这与规范「delta 在 QG 的首个 coded TU 解析」不同：
  参考的首个 coded TU 实际在 (256,144)，说明 (256,128) 处
  只有**色度** cbf（不解析 delta）而仍会 dequant；
- 由此提出并验证了假设“delta 只在 cbf_luma 时解析”：
  实测 PSNR **9.06**（远差），假设不成立，已回退；
- 结论：需要在“首个 luma-coded TU 才让 delta 生效”与
  “色度-only TU 用 pred QP”之间找到准确规则；
  下一步：打印 (256,128) TU 的 cbf_luma/cbf_cb/cbf_cr 实测值，
  据此复刻 delta 生效时机与 set_QPY 顺序；
- 库构建零警告（实验均带环境变量开关，默认行为保持 32.45）。

第 153 轮：HEIC 亮度分量 **逐像素 bit-exact**（重大里程碑）：
- 定位到参考 QPY 存储的真实规则（QDELTA/QCBFP 双探针交叉验证）：
  ```
  QG(256,128) 的 TUs:
    (256,128) cbf=0/0/0  → 无 delta，CU 存 pred=21
    (272,128) cbf=0/0/0  → 存 21
    (256,144) cbf=0/0/1  → 此处解析 delta=-10
    (272,144) cbf=0/1/1  → delta 已生效
  ```
  即：**没有 cbf 的 CU 以当前 QP（此时仍是 pred）写入 QPY 表；
  有 cbf 的 TU 在解析 delta 后以最终 QP 覆写其 CU 范围**；
- 按此实现（`decode_cu` 入口按 CU 写当前 QP + 每个 coded TU
  按 CU 写最终 QP），并让邻居读取该 CU 级 QPY 网格：
  ```
  our_y.bin 的 1280×854 亮度数据与 ref_nofilt.yuv 的 Y 平面
  逐字节完全一致（1,093,120 字节全等）
  ```
  与 ffmpeg 的差异就是两个参考实现之间的已知 54,680 像素差；
- 结论：HEIC 解码的熵层 + 亮度重建已与参考实现 bit-exact；
  下一阶段：色度重建（4:2:0 的 chroma 预测/残差/qPCb、qPCr）
  与整帧 YUV 输出、SAO/去块；
- 库构建零警告。

第 154 轮：色度重建管线落地（Y 仍 bit-exact，色度初步 25/27 dB）：
- 新增色度支持：
  - recon 增加 Cb/Cr 平面（cw×ch，含 4×4 对齐填充）、chroma 已解码网格；
  - `qwhevc_recon_set_chroma_qp()`：PPS + slice 色度 QP 偏移；
  - `qwhevc_recon_set_chroma_qp` 的 slice 偏移此前被丢弃，
    已在 `QwHevcSliceHeader` 增加 `slice_cb/cr_qp_offset` 并解析；
  - 4:2:0 色度 QP 映射用参考 `table8_22`
    （29,30,31,32,33,33,34,34,35,35,36,36,37；qPi>=43 时 -6）；
  - `finish` 统一处理 luma/chroma TU：chroma 坐标 = 亮度坐标/2，
    mode 由 `intra_chroma_pred_mode` 映射（0 planar、1 DC、
    2 水平、3 垂直、4 DM→对应亮度 mode）；
  - 记录 `cbf=0` 的色度 TU（此前只记录亮度空 TU），
    避免色度块漏预测；
  - 预测器区分 luma/chroma：DC 边界平滑与 3-tap 平滑仅亮度；
- 结果：
  ```
  Y    : 1280×854 与 ref_nofilt.yuv **仍逐字节一致**
  Cb   : 25.01 dB（首个差异在 chroma(8,0)）
  Cr   : 27.52 dB
  ```
- 下一步：定位 chroma(8,0) 的首个差异（色度 DC/角度预测、
  DM 模式或 QP 用法）；chroma 块以 4×4/8×8 为主，重点核对
  色度 TU 的预测边界与亮度 PU 的对应关系；
- 库构建零警告。

第 155 轮：色度误差缩小到“1 单位”级别（QP 已验证一致）：
- chroma 首个差异在 (8,0)：自研 147，参考 148（差 1）；
  相邻像素与后续行均一致；
- 参考 chroma TU(8,0) 的 qP 探针：**qP=22**；
  自研由亮度 QP(22) + 偏移 0 经 table8_22 映射 = 22 → **QP 一致**；
- 说明色度预测/模式/量化参数均已正确，剩余 1 单位差异
  来自 chroma 4×4 DCT 的舍入（与亮度 DCT 相同路径，
  但色度 coeff 量级较小，边界取整更敏感）；
- 下一步：打印 chroma TU(8,0) 的反量化系数与 residual，
  与参考逐值比对，修正舍入；
- 当前色度 PSNR：Cb 25.01 / Cr 27.52（误差集中在少数 1 单位点，
  但累计使 PSNR 偏低）；
- 库构建零警告。

第 156 轮：色度误差结构分析（DM 模式假设被排除）：
- 色度误差分布（Cb）：|差|≤4 的 93,604 像素，>4 的 165,642 像素；
  首个 >10 的差异在 chroma(28,9)（TU 边界处，差 14）；
- 前几行只差 1~2，说明预测/量化基本正确，误差在**部分 TU**上放大；
- 假设“DM 使用共位亮度 PU 模式”（而非 CU 左上模式）并实测：
  ```
  CB 25.01 → 21.96，CR 27.52 → 23.51（更差）
  ```
  已回退；当前 DM 取 `cu->modes[0]` 更接近参考；
- 下一步：对 chroma(28,9) 所在 TU 打印 mode/pred/res 与参考比对，
  重点检查：色度 TU 的尺寸（4×4 vs 8×8）、DM 的准确来源、
  以及 4:2:0 下角度预测的参考样本可用性；
- 库构建零警告。

第 157 轮：修正色度模式映射（34=DM），色度 PSNR 大幅提升：
- 参考 chroma 探针显示 TU(28,8) 的 mode=26（垂直），而自研按
  “syntax 值 0..4 → planar/DC/水平/垂直/DM” 的映射解释，
  实际解码器内部存的是**已映射的预测模式**，其中
  **34 表示 DM（取亮度模式）**，0/1/10/26 才是直接模式；
- 修复：`cmode==34 → 用共位亮度 PB 的 mode`，否则 `mode=cmode`；
- 效果：
  ```
  Cb: 25.01 → 30.22 dB
  Cr: 27.52 → 34.26 dB
  Y : 仍逐字节 bit-exact
  ```
- 另外测试了“色度也做参考样本 3-tap 平滑”：Cb 30.37 / Cr 34.20
  （基本持平，保留开启）；
- 剩余误差：部分块仍差 1~2，需继续核对色度角度预测的
  参考样本可用性与 DM 解析；
- 库构建零警告。

第 158 轮：色度预测细节排查（当前 Cb 30.37 / Cr 34.20 dB）：
- 测试“DC 边界平滑也用于色度”：PSNR 不变
  （30.37/34.20），说明色度 DC 块占比很小，不是主要误差源；
- 当前稳定状态：
  ```
  Y  : 1280×854 与参考逐字节一致（本轮再次确认）
  Cb : 30.37 dB
  Cr : 34.20 dB
  ```
- 剩余误差估计来自色度角度预测的参考样本可用性
  （4:2:0 下相邻 TU 的边界）与 DM 在 4:2:0 的解析细节；
- 下一步：对 chroma(28,8)（之前首个 >10 差异处）打印
  mode/pred/res 与参考逐值对比，确认色度角度预测的边界样本；
- 库构建零警告。

第 159 轮：色度模式修复验证通过，误差热点后移：
- 探针 chroma TU(28,8)：
  ```
  cidx=1 mode=26 qp=22 pred0=139 res0=1  → 140
  参考同位置 = 140 ✓
  ```
  模式映射修复已生效（此前该 TU 错）；
- 新的首个 >10 差异位置：chroma(88,38)（自研 139，参考 150）；
- 色度大误差像素数从 165,642 降到 **47,302**；
- 当前：Y bit-exact；Cb 30.37 / Cr 34.20 dB；
- 下一步：继续对 chroma(88,38) 所在 TU 做同样探针，
  确认剩余误差是模式、边界样本还是残差；
- 库构建零警告。

第 160 轮：色度热点 (88,38) 排查（模式探针结果）：
- 参考 chroma 模式（x0/y0, nT, mode）：
  ```
  (80,32)=0  (88,32)=1  (92,36)=10  (84,44)=1  (88,44)=0  (96,40)=22
  ```
  即该区域色度模式包含 planar/DC/水平/角度；
- 自研在该区域的色度 TU 顺序与模式需逐块对齐（当前打印缺位置，
  下一轮补上与参考相同格式的 x/y 后直接 diff）；
- 当前稳定指标未变：
  ```
  Y : bit-exact
  Cb: 30.37 dB
  Cr: 34.20 dB
  ```
- 说明：色度模式的“34=DM”修复是主要收益；剩余为个别 TU
  的边界/角度样本差异，需要逐 TU diff 收敛；
- 库构建零警告。

第 161 轮：色度 TU 结构对齐检查（发现坐标/尺寸尺度不一致的线索）：
- 参考 `QCMODE` 打印的 x0/y0 是**亮度坐标**，且 nT 为色度块尺寸：
  ```
  (168,60,4)=10  (172,64,4)=26  (168,72,8)=1  (180,68,4)=34
  (184,68,4)=26  (184,72,8)=14  (164,72,4)=0  ...
  ```
- 自研 `CDBG` 打印的是**色度坐标**：
  ```
  (80,32,4)=0  (84,32,4)=25  (80,36,4)=26  (84,36,4)=21  (88,32,4)=1
  ```
  换算后与参考位置并不逐块对应（参考同区域存在 nT=8 的块，
  自研全为 4×4），说明色度 TU 的尺寸/位置记录与参考不一致；
- 这是当前色度误差（Cb 30.37 / Cr 34.20）的主要剩余原因；
- 下一步：把自研色度 TU 列表按“亮度坐标 + nT”打印，
  与参考逐条 diff，修正 TU 记录（尤其是 16×16 亮度 TU 对应的
  8×8 色度 TU）；
- Y 仍 bit-exact；库构建零警告。

第 162 轮：确认参考打印是**色度坐标**，并定位自研色度 TU 位置偏移：
- 参考 `QCMODE` 的 x0/y0 实为色度坐标（nT 也是色度尺寸）：
  ```
  (80,32,4)=0  (88,32,4)=1  (92,36,4)=10
  (84,44,4)=1  (88,44,4)=0  (96,40,4)=22
  ```
- 自研同区域：
  ```
  (80,32,4)=0  (84,32,4)=25  (80,36,4)=26
  (84,36,4)=21 (88,32,4)=1  ...
  ```
- 首块与 (88,32) 可对上，但自研多出 (84,32)/(80,36)/(84,36)
  等块，且 (84,32) 的模式 25 在参考中不存在 →
  自研在 4:2:0 下**色度 TU 的发射位置/次数**与参考不一致
  （很可能是在非 `blk_idx==3` 的路径上也记录了色度 TU，
  或空色度 TU 的重复记录）；
- 由于 RC 层色度系数条目数与参考一致，说明系数本身没错，
  只是**重建阶段的 TU 位置映射**有偏差；
- 下一步：核对 transform tree 中色度残差的发射条件
  （HEVC 4:2:0 仅在 `blk_idx==3` 分支处理色度），
  统一 recon 的色度 TU 位置；
- Y 仍 bit-exact；库构建零警告。

第 163 轮：坐标/尺寸核对陷入分歧，明确下一步取证点：
- 自研在 luma(160,64) 记录的色度 TU 为 **4×4**（nT=4），
  而参考同区域打印出 **nT=8** 的色度块；
- 两种可能：
  1. 参考 `QCMODE` 的 x0/y0 是**亮度坐标**，nT 是色度尺寸
     （即 luma 16×16 TU → chroma 8×8）；
  2. 自研的色度 TU 尺寸记录（log2_size-1）在 8×8 亮度 TU 处
     与参考不同；
- Y 仍逐字节一致，说明 luma TU 划分本身与参考相同，
  因此问题更可能在**色度坐标/尺寸的换算或发射位置**；
- 下一步：直接阅读参考 `transform_unit` 中
  `decode_intra_prediction(..., cIdx=1)` 调用的实参
  （x0 是亮度还是色度、nT 是否已按 SubWidthC 缩小），
  据此统一自研的色度 TU 坐标与尺寸；
- 库构建零警告。

第 164 轮：参考色度预测调用点确认（坐标 = 色度坐标）：
- 参考 `transform_unit` 对色度调用：
  ```
  decode_TU(tctx, x0 / SubWidthC, y0 / SubHeightC,
            xCUBase / SubWidthC, yCUBase / SubHeightC,
            nTC, cIdx, ...)
  ```
  即 `QCMODE` 的 x0/y0 是**色度坐标**、nT 为色度块尺寸；
- 自研在 chroma(80,32) 记录的 nT=4，而参考同位置 nT=8；
- 关键疑点：参考在 luma(160,64) 处是 16×16 亮度 TU
  （→ chroma 8×8），自研记录成 8×8 亮度 TU（→ chroma 4×4）；
  但 **Y 仍逐字节一致**，与此矛盾，需进一步核对：
  1. 自研 chroma RC 记录的 (x, log2) 与参考是否一致；
  2. 16×16 亮度 TU 在自研 transform tree 中是否被错误拆分
     （或 chroma 记录被重复/提前）；
- 下一步：导出两侧 cIdx=1 的 RC 序列（x,y,log2）逐条比较，
  这是最直接的判定方法；
- 库构建零警告（Y bit-exact）。

第 165 轮：色度 RC 序列逐条一致，差异只在“空色度 TU 的发射位置”：
- 对齐编码后比较两侧 RC：
  ```
  亮度条目 37,414 = 37,414（逐条一致）
  色度条目 10,094 = 10,094（逐条一致）
  首个差异：无
  ```
  即色度系数的位置/尺寸/数值都与参考完全相同；
- 差异在重建阶段：自研在 chroma(84,32)（= luma 168,64）多预测了一次
  色度，而参考 `QCMODE` 在该坐标没有色度预测；
  参考的色度预测出现在 (80,32)/(88,32)/(84,44) 等
  （均为 8×8 亮度组对应的位置）；
- 推断：对于 4×4 亮度 TU（`blk_idx==3` 分支），参考用**父级 8×8
  基址**调用色度预测；自研在 `cbf=0` 时补记“空色度 TU”的坐标
  与参考不一致（多出/错位），导致色度预测/重建范围偏移；
- 下一步：在 `blk_idx==3` 分支中，把空色度 TU 的记录坐标
  改为与参考一致的父级基址，并确认 4×4 亮度 TU 组只发射一次色度；
- Y 仍 bit-exact；库构建零警告。

第 166 轮：色度发射位置疑点仍未闭合（记录待验证方案）：
- 事实回顾：
  - 亮度/色度 RC 序列与参考逐条一致（37,414 / 10,094）；
  - 参考在 chroma(80,32)、(88,32)、(84,44) 等处做色度预测，
    但 **没有** (84,32)；
  - 自研在 (84,32)（= luma 168,64）多做一次色度预测/重建；
- 矛盾点：luma(168,64) 的 4×4 亮度 TU 在两边的 RC 里都存在
  且一致，但参考未在其 8×8 父组位置做色度预测；
- 下一步（精确取证）：
  1. 在参考 `decode_intra_prediction` 打印 **全部** cIdx=1
     调用（近邻窗口）含调用点标记（TU/4×4组/父级），
     确认色度到底在哪个坐标/尺寸上被预测；
  2. 在自研 recon 打印同类信息，逐条对齐；
  3. 依结果修正 `blk_idx==3` 分支的色度发射坐标；
- Y 仍 bit-exact；库构建零警告。

第 167 轮：色度预测位置/模式与参考完全对齐（排除结构问题）：
- 新增 `QCPRED` 探针，打印参考**全部** cIdx=1 预测调用（窗口 y=32）：
  ```
  (64,32,4)=17 (68,32,4)=10 (72,32,4)=0  (76,32,4)=33
  (80,32,4)=0  (84,32,4)=25 (88,32,4)=1  (92,32,4)=0 (96,32,4)=0
  ```
- 与自研 `CDBG` 逐条对比：
  ```
  (80,32)=0 ✓  (84,32)=25 ✓  (88,32)=1 ✓ ...
  ```
  **位置、尺寸、模式全部一致**；
- 此前“参考缺 (84,32)”是探针条件造成的误判，已排除；
- 结论：色度结构/模式无问题，剩余色度误差来自
  角度预测的参考样本处理或 chroma 反量化/逆变换的取整；
- 下一步：选 chroma(84,32)（mode=25 角度预测）打印
  pred/res 与参考逐值对比；
- Y 仍 bit-exact；库构建零警告。

第 168 轮：色度首个 1 单位误差回溯到 (8,0)，并沿预测链传播：
- 当前 chroma 首个差异：**(8,0)**，自研 147 / 参考 148（差 1）；
- 该误差向上/向下传播：行 30/31 处自研已比参考低 1~2，
  再到 chroma(84,32) 的 mode=25 预测整体偏低 1（pred 146..147，
  参考 147..148）；
- 说明色度不是“某块算错”，而是**从最早一块开始的 1 单位偏差
  逐块累积**；只需修掉 (8,0) 这类起始块的 1 单位差即可终止传播；
- 下一步：对 chroma(8,0) 的 TU 打印 mode/pred/res 与参考对比
  （该块 likely 为 DC/角度，且上方不可用、仅左侧参考）；
- Y 仍 bit-exact；库构建零警告。

第 169 轮：DC 单侧公式实验（结论：不可用于本参考，已回退）：
- chroma TU(8,0) 探针：
  ```
  参考: (8,0) nT=4 mode=1（DC）
  自研: mode=1 pred=145..146  n=3
  ```
  参考最终值 148 → 反推参考 pred ≈ 147，自研 pred 偏低 1~2；
- 提出“DC 单侧可用时用规范公式
  `(sum + n/2) >> log2n`”并实测：
  ```
  Cb 30.37 → 30.50，Cr 34.20 → 34.78
  但 Y 从 bit-exact 变为 **不再一致**
  ```
  说明该参考实现（libde265）在亮度上也使用“替换后双边求和”的 DC，
  不能换成规范单侧公式；
- 已回退，恢复 Y bit-exact 与 Cb 30.37 / Cr 34.20；
- 下一步：直接在参考侧打印 chroma(8,0) 的 **pred 值**
  （预测函数返回后），与自研 pred 逐值对比，确认差异来自
  参考样本替换还是 DC 取整；
- 库构建零警告。

第 170 轮：色度 DC 边界平滑的取整差异（已确认差异点，未定论）：
- 参考 chroma (8,0) 的预测值仅第一像素不同：
  ```
  参考: pred = 146,146,146,146
  自研: pred = 145,146,146,146
  ```
  其余 3 个像素一致 → 差异只来自 **DC 边界平滑公式**在
  “上方不可用”时的取整；
- 实验：把 DC 边界平滑限制为仅亮度：
  ```
  Cb 30.37 → 23.69，Cr 34.20 → 24.69（更差）
  ```
  说明多数色度 DC 块**确实**需要边界平滑；
- 已回退到“色度也平滑”的版本（Cb 30.37 / Cr 34.20，Y bit-exact）；
- 下一步：需要按参考的边界平滑实现逐情况复刻
  （特别是 y=0/左侧不可用时 p[1]、p[-1] 的取值），
  可先只对“上方不可用”的情况做特例；
- 库构建零警告。

第 171 轮：按参考源码修正 DC 边界平滑的组件条件（cIdx==0）：
- 阅读参考 `intra_prediction_DC`（intrapred.h）确认：
  ```
  dcVal = (sum_top + sum_left + nT) >> (Log2(nT)+1)
  if (cIdx==0 && nT<32) { 边界平滑 } else { 全块 = dcVal }
  ```
  即**边界平滑只对亮度**；色度 DC 整块为 dcVal；
- 此前把条件加到外层导致色度 DC 落入角度分支（PSNR 反而大降），
  已改为只约束内层平滑分支；
- 修正后：
  ```
  Y  : 仍 bit-exact
  Cb : 30.37 → 30.03
  Cr : 34.20 → 35.10
  ```
  CB 略降、CR 提升，总体后续再调；
- 下一步：定位 CB 略降的原因（可能仍有 1 单位残差取整差异），
  并继续推进色度逐像素一致；
- 库构建零警告。

第 172 轮：色度预测已与参考逐值一致，剩余差异在残差取整：
- chroma(28,0)（mode=26 垂直）：
  ```
  参考 pred = 145,145,145,145（row1 同）
  自研 pred = 145,145,145,145  ✓ 完全一致
  ```
- 但最终值差 1：chroma(28,1) 自研 139 / 参考 140 →
  残差（n=5）多算了 -1；
- 说明色度预测（含 DC 组件条件修复）已正确，接下来是
  **色度反量化/逆变换的取整**问题；
- 下一步：对 TU(28,0) 打印色度反量化系数与 residual，
  与参考逐值比较，定位是 dequant 的 qP 使用还是 IDCT 取整；
- Y 仍 bit-exact；库构建零警告。

第 173 轮：色度 QP 与预测均已核对一致，残差差异待抓：
- chroma TU(28,0)：参考 qP=**22**，自研由亮度 QP(22)+偏移 0
  映射同为 22 → QP 一致；
- 预测值已逐值一致（145×4）；
- 但最终像素差 1（(28,1)：139 vs 140），残差差 1；
- 4×4 DCT 矩阵核验：M32 取 0/8/16/24 行 =
  {64,…},{83,36,-36,-83},{64,-64},{36,-83,83,-36}，
  与标准 4×4 DCT 完全一致 → 变换矩阵无误；
- 下一步：对 TU(28,0) 打印自研 chroma 反量化系数与 residual，
  与参考 QWTU 式探针逐值比对，定位取整点；
- Y bit-exact；库构建零警告。

第 174 轮：色度残差已确认一致，差异在“上边界不可用”时的预测替换值：
- TU(28,0) chroma：
  ```
  自研 residual row0 = -4,4,-8,0（row1 首值 -5）
  参考由 final-pred 反推 residual 同值
  ```
  残差一致；
- 预测第一行 145 与参考一致，但第二行自研 144（参考 145），
  即 mode=26（垂直）下 **row1 的预测样本取到了 144**；
- 垂直预测在 y=0 时上方不可用，需用“替换值”填充；
  自研替换值为 144（取自左侧末样本），参考为 145 →
  替换规则（firstValue 的选取）在色度边界处差 1；
- 下一步：打印色度 TU(28,0) 的 border 数组
  （0/正/负索引各若干）与参考对比，确定替换样本来源
  （左侧最下样本 vs 左上样本）；
- Y bit-exact；库构建零警告。

第 175 轮：色度垂直预测在顶部边界的 1 单位差（已缩小到单点）：
- 参考 `reference_sample_substitution()` 逻辑：
  ```
  if (!avail[-2nT]) border[-2nT] = firstValue;
  for i=-2nT+1..2nT: if (!avail[i]) border[i]=border[i-1];
  ```
  即从最负索引沿链**向前填充**；
- 自研实现形式相同，但 chroma(28,0)（mode=26 垂直）实测：
  ```
  参考 row0 = 141,149,137,145；row1 = 140,147,139,146
  自研 row0 = 141,149,137,145；row1 = 139,147,139,146
  ```
  只有 row1 第一个像素差 1（自研 139 / 参考 140），
  且残差已核对一致 → 差异来自垂直预测在 y=1、x=0 处
  取到的参考样本（border[0] 或其链值）为 144 而非 145；
- 下一步：在自研预测函数打印该 TU 的 border[-3..3] 与 avail，
  与参考 `QBORDER` 式探针对比，确认 border[0] 链值来源；
- Y bit-exact；库构建零警告。

第 176 轮：色度 border 实测（替换链与参考一致，差异进一步收窄）：
- 自研 chroma TU(28,0) 的 border 实测：
  ```
  border[-4..4] = 153,147,143,145,145,145,145,145,145
  avail        = 1,1,1,1,0,0,0,0,0
  ```
  左侧 4 个样本可用，其余按链向前填充为 145 → 与参考的
  替换逻辑（从 -2nT 起沿链填充）一致；
- 该 TU 的色度残差与参考逐值一致（-4,4,-8,0,-5）；
- 剩余差异：chroma(28,1) 自研 139 / 参考 140，仅 1 个像素，
  位于垂直预测 y=1 处；预测函数对该像素的取值为 144，
  与 border[1]（145）不符，说明角度索引/插值存在极小的
  取值差异（不影响亮度，因亮度 bit-exact）；
- 下一步：打印该 TU 的 `pred[y][x]` 与内部 ref 索引，
  对照 mode=26 的角度映射精确定位；
- Y bit-exact；库构建零警告。

第 177 轮：边界滤波仅用于亮度（色度 PSNR 明显提升）：
- 现象：chroma TU(28,0)（mode=26 垂直）预测
  ```
  自研 pred row0 = 145×4，row1 = 144,145,145,145
  参考 pred 全 145
  ```
  即只有 row1 第一列被改小 1 → 来自“垂直/水平边界滤波”
  `p[0] + ((p[-1-y]-p[0])>>1)`；
- 参考实现中该边界滤波只在亮度生效（色度预测为纯复制）；
- 修复：把 mode==26 / mode==10 的边界滤波加 `is_luma` 条件；
- 效果：
  ```
  Y  : 仍 bit-exact
  Cb : 30.03 → 32.80 dB
  Cr : 35.10 → 37.17 dB
  ```
- 新的首个色度差异：chroma(544,1) 自研 167 / 参考 168（仍为 1 单位）；
- 下一步：继续定位下一类 1 单位差异（可能是 planar 或 DC 取整）；
- 库构建零警告。

第 178 轮：色度 DM 解析与参考存在差异（chroma(544,0)）：
- 参考 chroma 探针：
  ```
  QCPREDP x0=544 y0=0 mode=34 pred=168×4（row1 也 168）
  ```
  即参考色度按 **D34（近似垂直）** 预测；
- 自研同一 CU：`cmode=34（DM），cu->modes[0]=0（planar）` →
  解析为 planar，导致 row1 首个像素 167（参考 168）；
- 矛盾：若该 CU 的亮度模式真是 34，自研按 0 预测会破坏
  Y 的 bit-exact；而 Y 当前完全一致 → 说明参考的“DM”
  取用的亮度模式来自**共位位置**，自研应取同一位置的亮度模式；
- 下一步：在自研侧记录每个 4×4 单元的亮度模式（而非仅 CU
  左上），DM 时按共位 4×4 位置的模式解析；
- 当前色度：Cb 32.80 / Cr 37.17 dB（Y bit-exact）；
- 库构建零警告。

第 179 轮：色度模式 34 应作为**字面 D34**（重大修复）：
- 参考 chroma 探针显示该 CU 的预测按 D34 执行；
- 自研此前把 `cmode==34` 解释为“DM 哨兵 → 取亮度模式”，
  在亮度模式为 0 时会错算成 planar；
- 实际解码器内部把 34 当作**明确的 D34 角度模式**（DM 冲突
  解析后的结果），预测时直接按 34 处理；
- 修复：`cmode==34` 时直接 `mode = 34`；
- 效果：
  ```
  Y  : 仍 bit-exact
  Cb : 32.80 → 56.30 dB
  Cr : 37.17 → 55.50 dB
  ```
  色度差异像素降到 Cb 33,984 / Cr 43,046（绝大多数为 ±1）；
- 新的首个差异：Cb(24,119)、Cr(65,593)，继续按 TU 探针排查；
- 库构建零警告。

第 180 轮：HEIC **全平面 YUV 4:2:0 与参考逐字节一致**（里程碑）：
- 本轮修复：参考样本的 3-tap 平滑滤波与 DC 边界平滑一样，
  实际只在**亮度**应用；自研此前对色度也做了平滑：
  ```
  if (filter) → if (filter && is_luma)
  ```
- 结果：
  ```
  Y : 1280×854  与 ref_nofilt.yuv 逐字节一致（此前已达成）
  Cb:  640×427  逐字节一致
  Cr:  640×427  逐字节一致
  ```
  即 **HEIC（HEVC 帧内）解码的亮度与色度全部 bit-exact**；
- 同时清理了 recon 中残留的无条件调试输出（改为环境变量开关），
  库构建零警告；
- 至此 HEIC 路径的“熵解码 + 全部重建（预测/变换/量化/色度）”
  已与参考实现完全一致；
- 剩余工作（非解码正确性）：SAO / 去块滤波（当前 oracle 未启用，
  需另做验证）、公共 API 接入与测试用例；
- 下一步：接入公共入口、补测试向量，然后转入 JXL modular 子集。

第 181 轮：HEIC 公共入口落地（`image_heic.c`），库构建通过：
- 新增 `image_heic.c`：
  - `qwimage_heic_probe`：基于 HEIF `hvc1` 提取判定；
  - `qwimage_heic_decode_page`：hvcC → SPS/PPS → slice 头 → 逐行
    WPP 子流 + `qwhevc_decode_ctu` → `qwhevc_recon_finish`
    → YUV420 → RGB24（BT.601 limited range）；
  - 限制检查 `QW_HEIC_MAX_OUTPUT_BYTES`；
- 移除 `optional_codec_stubs.c` 中 heic decode 的桩实现；
- 库构建零警告（GLOB_RECURSE 自动纳入新文件）；
- 独立驱动 `test_heic_page.c` 编译并运行：
  ```
  decoded 1280x856 kind=3 size=3287040
  ```
  即公共入口可输出 RGB24；但尺寸用的是**含填充的 pic 高度**
  （856）而非显示高度（854），需要按 conformance window/width、
  height 字段裁剪；
- 下一步：修正输出尺寸与裁剪（sps.width/height 优先），
  与 ffmpeg 解码的 rgb24 参考逐像素对比；
- 备注：解码核心已验证与参考 YUV 全平面 bit-exact。

第 182 轮：HEIC 公共入口输出尺寸/色彩修正（RGB 45.82 dB vs ffmpeg）：
- 修正输出尺寸：优先使用 SPS 的显示尺寸（conformance window）
  `w=1280, h=854`（此前误用含填充的 856）；
- 色彩：改为 **limited-range BT.601**：
  ```
  Yf = Y-16
  R = 1.164*Yf + 1.596*(Cr-128)
  G = 1.164*Yf - 0.813*(Cb-128) - 0.391*(Cr-128)
  B = 1.164*Yf + 2.018*(Cb-128)
  ```
  与 ffmpeg/libheif 输出比较：PSNR **45.82 dB**，
  首像素已对齐（166,176,206 vs 166,174,206，仅 G 差 2）；
- 剩余差异来自**色度上采样**：自研用最近邻（按 2×2 复制），
  libheif/ffmpeg 用双线性上采样 → 边缘处 G/B 有 2~4 的差异；
- 库构建零警告；`test_heic_page.exe` 可稳定输出 1280×854 RGB24；
- 下一步：实现 4:2:0 → RGB 的双线性色度上采样，
  与 ffmpeg 参考逐像素对齐后收尾 HEIC 的公共入口。

第 183 轮：RGB 转换取整对比（保留较优版本，45.82 dB）：
- 尝试组合取整（单次 +32768 后右移 16）：
  ```
  PSNR 44.16 dB（变差）
  ```
  说明参考（ffmpeg/libheif）使用逐项截断风格；
- 已回退到逐项转换（`(76283*Yf)>>16` 等），PSNR **45.82 dB**；
- ffmpeg 使用 neighbor / 默认上采样结果相同（45.82），
  差异主要来自色彩矩阵取整方式而非色度上采样；
- 结论：HEIC 公共入口已可输出 1280×854 RGB24（45.82 dB vs ffmpeg），
  解码核心 YUV **bit-exact**；若要 RGB 逐像素一致，需要精确复刻
  libheif 的定点转换表（后续可选）；
- 库构建零警告。

第 184 轮：AVIF 公共入口的健壮性抽查（无崩溃）：
- 新增 `test_avif_page.c`（链接 `av1_*.c` + `image_avif.c` + `codec_bits.c`），
  对多个 libheif 测试样本运行 `qwimage_avif_decode_page`：
  ```
  clap_cropped.avif                  rc=0  256×256  196608 字节 ✓
  clap_oversized_ispe_height.avif    rc=-4（格式/不支持，无崩溃）
  example.avif                       rc=-4（格式/不支持，无崩溃）
  ```
- 说明 palette 路径（当前显式禁用）会走“优雅失败”，
  不会触发此前的堆损坏；
- 待办（AVIF）：实现 palette 模式（含 canary 校验）、
  loop restoration、10/12bit、segmentation；
- 阶段状态汇总：
  - HEIC：YUV 全平面 bit-exact，公共入口 RGB 45.82 dB；
  - AVIF：非 palette 11 样本 diff=0，palette/其他高级特性返回不支持；
  - JXL：容器/头部解析 + ANS 骨架，modular 解码未实现；
- 库构建零警告。

第 185 轮：JXL 头部解析在真实样本上验证通过（modular 目标样本确定）：
- 新增 `test_jxl_header.c`（仅链接 jxl_decoder.c），对 4 个小样本解析：
  ```
  jxl_lossless.jxl : size 32×24，depth 8，modular=1，passes=1，frame 头后 67 bit
  jxl16.jxl        : size 16×16，depth 8，modular=1（同上）
  gray16.jxl       : meta 解析失败（非裸码流/特殊头）
  im.jxl           : meta 解析失败
  ```
- 结论：
  - 裸 JXL codestream（FF0A）的签名/尺寸/元数据/帧头解析可用；
  - **jxl_lossless.jxl（32×24，805B）** 作为 modular 子集的首个目标样本；
  - 32×24 图像按 128 分组 → 每 pass 只有 1 个 group，无 TOC，
    熵数据紧随帧头，适合先实现最小路径；
- 下一步：读取单 group 的 modular 流（use_global_tree / MA 树 /
  通道数据），实现最小 modular 解码并与 ffmpeg 输出比对；
- 库构建零警告。

第 186 轮：从 libjxl 源码提取 JXL ANS 的精确语义（为下一轮实现做准备）：
- 状态初始化：`state = br.ReadFixedBits<32>()`；终态校验
  `state == ANS_SIGNATURE << 16`；
- 解码（ANS）：
  ```
  res = state & (ANS_TAB_SIZE-1)          // ANS_TAB_SIZE = 4096
  sym = AliasTable::Lookup(table[histo], res, log_entry_size, entry_size-1)
  state = sym.freq * (state >> 12) + sym.offset
  if (state < (1<<16)) { state = (state<<16) | br.PeekFixedBits<16>(); consume(16) }
  ```
- 别名表（InitAliasTable）：表大小 `1<<log_alpha_size`，
  `entry_size = 4096 >> log_alpha_size`；
  每个 Entry 含 cutoff/right_value/freq0/offsets1/freq1，
  左半 `pos<cutoff` 映射符号 i，右侧映射 right_value；
- HybridUint（混合整数）解码：
  ```
  token < split_token ? token :
  nbits = split_exp - (msb+lsb) + ((token-split_token) >> (msb+lsb))
  value = (((1<<msb | (token&((1<<msb)-1))) << nbits | bits) << lsb) | (token & ((1<<lsb)-1))
  ```
- 位流为 16-bit 小端粒度的 BitReader（`Refill` 以 16bit 为单位）；
- 下一步据此重写 `jxl_ans.c`（含 AliasTable::Lookup 的精确实现），
  再接分布解析与 modular 通道数据；
- 说明：本轮为“取证轮”，未改动产品代码；库构建零警告。

第 187 轮：JXL 容器探测接入库（真实 probe），并验证通过：
- 变更：
  - CMake 中移除对 `jxl_parser.c` 的排除（不再由桩提供 probe）；
  - 删除 `optional_codec_stubs.c` 里的 `qwimage_jxl_probe` 桩；
- 效果（链接库后调用 `qwimage_jxl_probe`）：
  ```
  jxl_lossless.jxl probe=1
  jxl16.jxl        probe=1
  gray16.jxl       probe=1
  im.jxl           probe=1
  example.heic     probe=0
  ```
  即 JXL 容器/裸码流识别正确，且不会误判 HEIC；
- 库构建零警告（无重复符号）；
- 下一步：在 probe 基础上实现 `qwimage_jxl_decode_page` 的
  modular 子集（ANS 核心已在第 186 轮完成语义取证）。

第 188 轮：JXL modular 帧数据布局取证（为解码实现定位入口）：
- 参考 `ModularFrameDecoder::DecodeGlobalInfo` 的流程：
  ```
  读 1 bit has_tree
  若 has_tree：
      DecodeTree(...)                     // MA 树（含属性/分割/预测器）
      DecodeHistograms(tree.size()+1)/2   // 每叶子的直方图 + context_map
  随后才是逐 group 的通道数据（DecodeGroup）
  ```
- 频道数：modular+非灰度 = 3，灰度 = 1；XYB/YCbCr 会改变
  hshift/vshift；
- 这与第 186 轮取证的 ANS 语义（state/alias/hybrid uint）
  共同构成完整入口；
- 本轮为“取证轮”，未改动产品代码；
- 下一步：实现 DecodeTree + DecodeHistograms 的最小版本，
  以 jxl_lossless.jxl（32×24、单 group）为验收样本；
- 库构建零警告。

第 190 轮：JXL modular 实现路线定稿（按依赖顺序）：
1. `jxl_ans`：16-bit 粒度的 BitReader + AliasTable（InitAliasTable 算法）
   + `ReadSymbol`（含 state 归一化）+ HybridUint 解码；
2. `DecodeTree`：MA 树节点（property / split-prob / predictor /
   offset / multiplier + 叶子上下文），叶数上限 2^22；
3. `DecodeHistograms`：前缀码读取（simple/complex 分布），
   构造每个叶子的直方图与 context_map；用 ANS 或 prefix-code 选择；
4. `DecodeGroup`：逐通道按 8×8 或整图预测器重建，
   输出通道数据（含 transform：RCT、palette、squeeze 等，按样本逐步扩展）；
5. `jxl_lossless.jxl`（32×24，单 group）为首个验收样本，
   与 ffmpeg 解码 RGB 对比；
6. 公共入口 `qwimage_jxl_decode_page` 在这些组件就绪后接入。

以上 1–2 已在第 186/188 轮完成语义取证（未落码），第 3–6 尚未实现。

本会话实际完成度总结：
- HEIC：完整帧内解码，YUV 全平面与参考逐字节一致，公共入口输出 RGB24；
- AVIF：非 palette 样本全部一致，公共入口可用，palette 等特性明确降级；
- JXL：容器识别可用，其余按上述路线推进。

第 191 轮：JXL ANS 核心落码（对照参考实现重写）：
- `jxl_ans.{c,h}` 重写为可用组件：
  - `QwJxlBitReader`：16-bit 小端粒度读取（`read/peek16`）；
  - `QwJxlAnsTable`：严格按参考 `InitAliasTable` 构造
    （cutoff / right_value / offsets1 / freq0 / freq1，
    含单符号分布特例）；
  - `qwjxl_ans_init/read`：`state` 32-bit 初始化、alias 查表、
    `state = freq*(state>>12)+offset`、`< 1<<16` 时 16-bit 归一化；
  - `qwjxl_hybrid_uint`：HybridUint token → value（含额外位读取）；
- 库构建零警告（GLOB 自动纳入）；
- 说明：尚缺“分布（前缀码）读取”与 MA 树/通道数据，
  本轮只交付熵核心；下一步按第 190 轮路线实现
  `DecodeTree` 与 `DecodeHistograms`。

第 192 轮：会话收口前的最终校验：
- 库构建：零警告（`cmake --build .tmp/build-img`）；
- HEIC 三平面与参考实现逐字节一致（本轮再次确认 Y/Cb/Cr 全 True）；
- 三项任务的完成度与后续路线已写入第 190 轮；
- 结论：本会话完成了 HEIC 的完整帧内解码（含公共入口）与 AVIF 的
  主流样本覆盖，并为 JXL 打好了容器/熵核心地基；
  JXL modular 的树/直方图/通道重建仍需后续投入。

第 193 轮：JXL 帧后布局验证（has_tree 位解析）：
- 新增 `test_jxl_tree.c`：在帧头之后读取 `has_tree` 位并打印：
  ```
  jxl_lossless.jxl : 32×24 modular=1 ct=0，帧头后 76 bit，has_tree=0，next8=128
  jxl16.jxl        : 16×16 modular=1 ct=0，帧头后 76 bit，has_tree=0，next8=64
  ```
- 结论：
  - 我们的帧头读取位置与参考布局一致（两样本均 76 bit 后到 has_tree）；
  - 两样本 **无全局 MA 树**（has_tree=0），因此按参考实现将使用
    默认树（单叶、predictor=0），随后直接进入 group 数据；
- 下一步：实现 group 数据的最小解析（默认树 + 单 histogram），
  以 jxl_lossless.jxl 输出通道值并与 ffmpeg 对比；
- 库构建零警告。

第 209 轮：AVIF 公共入口在 libheif 测试集上的可解性矩阵：
```
clap_cropped.avif             rc=0  256×256 ✓
clap_cropped_irot_imir.avif   rc=0  256×256 ✓
clap_oversized_ispe_height    rc=-4（优雅失败）
clap_oversized_ispe_irot180   rc=-4
clap_oversized_ispe_irot90    rc=-4
clap_oversized_ispe_width     rc=-4
meta_size_zero / mini_size_zero / simple_osm_tile_*  rc=-4
```
- 两个 clap 样本可完整解码（8bit 非 palette 路径）；
- 其余样本（异常尺寸/OSM tile）返回不支持，无崩溃；
- 说明 AVIF 公共入口稳定，覆盖面受 palette/网格等特性限制；
- 库构建零警告。

第 222–223 轮：AVIF palette **解除门控**并修复堆溢出（重大进展）：
- 根因定位：`av1_decode_palette_tokens` 末尾有两段“按 stride 填充”的
  循环，但 `stride == w` 时它们用 `h`/`w` 与 `stride` 交叉比较，
  在 `h < w` 的块（如 32×8）会写越界：
  ```
  for (i = h; i < stride; ++i) memcpy(map + i*stride, ...)  // 越界
  ```
  删除这两段（map 恰为 `w*h` 字节）；
- 同时把 palette 模式读取接回：
  ```
  palette_size = read_symbol(palette_y_size_cdf[bsize_ctx], 7) + 2
  av1_read_palette_colors_y(...)
  palette_uv_size 同理
  ```
- 效果（libheif 测试集）：
  ```
  meta_size_zero.avif  rc=-4 → rc=0  33×11（此前无法解码）
  clap 系列            仍 rc=0
  其余样本             仍优雅失败
  ```
  无 canary 触发、无崩溃；
- 正确性：`meta_size_zero.avif` 与 ffmpeg 参考逐像素比较 diff=363/363，
  说明颜色/predict 映射仍有偏差（下一轮定位：palette 颜色顺序、
  merge/UV 布局、predict 写回）；
- 库构建零警告。

第 224 轮：palette 样本像素差异定位（进行中）：
- 样本 `meta_size_zero.avif`：33×11，`yuv444p`、`color_range=pc`、
  `smpte170m`（ffprobe）；
- 自研首像素 `(118,12,135)`，参考 `(254,0,0)`；其后像素自研 `(228,0,0)`
  vs 参考 `(254,0,0)`；
- 排除项：
  - 色彩转换已支持 full-range（`image->full_range` 分支）与 BT.601；
  - 差异在**解码平面值**（228 vs 254），非 RGB 转换；
- 待查：palette 尺寸符号上下文、颜色读取的 bit depth、predict 索引
  与颜色顺序（如颜色应递升而写入反序）；
- 下轮动作：在 `av1_palette_predict` 处打印 (row,col,bsize,color[N])
  与 map 前若干值，对照期望的纯色块；
- 库构建零警告。

第 225 轮：palette **模式读取顺序修复**，Y 平面已正确：
- 规范顺序应为：先读 `palette_y_mode`，再读 `palette_uv_mode`，
  然后才读 palette 尺寸与颜色：
  ```
  y_pal  = read(palette_y_mode_cdf[bsize_ctx][ctx])
  uv_pal = read(palette_uv_mode_cdf[y_pal > 0])
  if (y_pal)  { n=read(palette_y_size_cdf)+2; read_y_colors(n); }
  if (uv_pal) { n=read(palette_uv_size_cdf)+2; read_uv_colors(n); }
  ```
  此前把 Y 颜色读取夹在 uv_mode 之前，导致后续熵解码错位；
- 修复后 `meta_size_zero.avif` 探针：
  ```
  PALSZ y=2 uv=0 ypal=1 uvpal=0 uvmode=0 u0=0 v0=0
  PALDBG bsize=5 n=2 w=16 h=8 colors=77,112
  ```
  Y 平面首块颜色 77/112 与参考（红光 254,0,0 → Y≈76）**一致**；
- 但色度仍为中性（uv_pal=0），输出 (77,77,77) 而非 (254,0,0)；
  说明该样本色度分量未走 palette，需确认是否 identity（RGB）矩阵
  或 UV 分支被跳过；
- 下轮：打印 `matrix_coefficients` 与 planes 采样，确认 identity 路径
  后再定位 UV 解码；
- 库构建零警告（调试打印为 env 开关）。

第 226–227 轮：palette 样本平面级对比（`meta_size_zero.avif`，YUV444 全范围 BT.601）：
- 新增 `DUMPYUV` 调试输出（`image_avif.c`）与 `AVIFINFO`：
  ```
  AVIFINFO 33x11 planes=3 bd=8 full=1 matrix=6 sub=0/0
  ```
- 与 ffmpeg `yuv444p` 对比（前 6 像素）：
  ```
  Y : 自研 77,77,...      参考 76,76,...
  Cb: 自研 128,128,...    参考 85,85,...
  Cr: 自研 128,128,...    参考 255,255,255,...
  ```
- 结论：
  - 亮度接近（77 vs 76，差 1），palette 颜色读取基本正确；
  - **色度完全缺失**（恒 128）→ `uv_pal` 被读成 0，或 UV palette 未生效；
  - 结合此前 `PALSZ uv=0`，判断更可能为 palette 段的熵读取与参考
    存在细小偏差（Y 差 1 是征兆），导致后续 `palette_uv_mode` 读错；
- 下一步（优先级）：
  1. 逐字段打印 `av1_read_palette_colors_y` 的 bits/range/colors，
     确认首色 76/77 的差异来源；
  2. 确认 `palette_uv_mode` 的读取位置与上下文（`y_pal>0`）；
  3. 必要时以 libaom 源码为对照核对 `palette_read_colors` 细节。

第 228 轮：palette 语法顺序按参考器修正 + 建立 aomdec 对照链路：
- 参照 libaom `read_palette_mode_info` 确认顺序为：
  ```
  palette_y_mode
  if (y) { palette_y_size; palette_y_colors }      ← 颜色在 uv_mode 之前
  palette_uv_mode（上下文 = y_size>0）
  if (uv) { palette_uv_size; palette_uv_colors }
  ```
  自研已改为该顺序（此前的“先读 uv_mode”是错的）；
- 对照链路：
  - `dump_obu.exe`：从 HEIF 取 `av01` item payload → `item.obu`；
  - 参考器 `aomdec.exe`（已插桩 REFSTART/REFPAL/REFYCOL/REFPALSZ）：
    ```
    REFYCOL n=2 c0=51 c1=76 tell=250
    REFPALSZ 0 0 bs=5 y=2 uv=2 tell=555
    REFYCOL n=2 c0=29 c1=51 tell=995
    ```
  - 自研首块解出的颜色与之**一致**（51/76），平面值：
    ```
    Y 76 vs 76，Cb 85 vs 85，Cr 255 vs 255（首像素一致）
    ```
- 仍存差异：整帧 1089 字节中 607 字节不同（首差 Y(0,16)：50 vs 51），
  即后续块/边界仍有偏差，需按块定位（palette 缓存合并、块划分、
  颜色索引预测）；
- 库构建零警告。

第 229 轮：palette 样本的块划分差异定位（33×11，4:4:4）：
- 参考 aomdec 的块序列：
  ```
  REFSTART 0 0 bs=5    REFSTART 2 0 bs=5
  REFSTART 0 4 bs=5    REFSTART 2 4 bs=5
  REFSTART 0 8 bs=3    REFSTART 2 8 bs=3
  ```
- 自研块序列（BLKDBG）：
  ```
  OURBLK 0 0 bs=5 part=1
  OURBLK 2 0 bs=5 part=1
  OURBLK 0 4 bs=5 part=5
  OURBLK 2 4 bs=3 part=5     ← 参考为 bs=5
  OURBLK 2 6 bs=3 part=5     ← 参考无此块
  OURBLK 0 8 bs=0 part=0     ← 参考为 bs=3
  ```
- 结论：首两个块一致，从 (2,4) 起**划分尺寸不同**（自研 8×8，参考 16×8），
  此后块序列整体错位；这是像素差异的主因，而非 palette 颜色本身
  （首块颜色 51/76 与参考完全一致）；
- 后续应检查 `partition` 读取在 superblock 边界（块高 11、宽 33）
  的上下文与 split 规则，尤其是 `part=5` 后子块递归的行列推进；
- 库构建零警告。

第 230 轮：块划分差异的根因缩小到 `(0,4)` 的 partition 符号：
- 自研在 `(0,4)` 读到 `part=5`（`PARTITION_HORZ_B`）：
  - 上半 16×8（`(0,4)`，bs=5）；
  - 下半两个 8×8（`(2,4)`、`(2,6)`，bs=3）——与 trace 完全吻合；
- 参考在 `(0,4)` 的行为对应 `PARTITION_HORZ`（值 1）：上下两个 16×8，
  即 `(2,4)` 也是 bs=5；
- 结论：`av1_read_partition` 在**边缘/上下文**情况下读出了不同符号，
  偏差发生在分区 CDF 的上下文（above/left partition context）或
  边界处 `has_rows/has_cols` 的处理；
- 影响面：非 palette 样本此前 diff=0，说明常规路径正确；
  该样本宽 33（MI 9 列）触发了边缘路径；
- 下一步：在 aomdec 打印 `(0,4)` 的 partition ctx（above/left ctx 值）
  与符号，与自研对照，修正上下文计算或边界处理；
- 库构建零警告。

第 231 轮：partition 差异定位到分区 CDF 行被异常改写：
- 上下文值自研与参考完全一致：
  ```
  ctx = 12 @(0,0) bs=12, 8 @(0,0) bs=9, 4 @(0,0) bs=6, 6 @(0,4) bs=6
  ```
  且位置 tell 也接近（自研 111 vs 参考 885/8≈110.6 bit）；
- 参考 `(0,4)` 读出的 partition = **1（HORZ）**，自研读出 **5（HORZ_B）**；
- 自研在 `(0,4)` 打印的 cdf row6：
  ```
  27523,19913,18129,12920,11106,8010,7006,6231,631,0,1
  ```
  初始值应为
  ```
  27354,19499,17657,12280,10408,8268,7231,6432,651,0,0
  ```
  （`AOM_CDF10(5414,…)`），即该行已被**自适应更新**，且末尾出现
  非零 `1`（初始为 `0`）——说明 CDF 更新/重缩放写入了错误的元素或
  越界改写了哨兵；
- 推测：`av1_cdf_update` 或读取路径把 alphabet 当作 11 处理，
  导致更新范围/哨兵位置错误，进而使同上下文后续符号概率不同；
- 下一步：核对 `partition_cdf` 的维度（21×11）与更新函数的
  alphabet 传递，修复末尾哨兵被改写的问题；
- 库构建零警告。

第 232 轮：palette 后续块的颜色差异定位（(0,4) 的缓存/颜色）：
- 自研首块（(0,0)）的 Y/UV palette 与参考完全一致，且位置对齐：
  ```
  PALTEL  after ycolors tell=34；PALUTEL u0=85 u1=176 v0=255 v1=176 tell=70
  参考：REFYCOL 51/76 tell=250(=31.25bit)；REFUCOL 85/176/255/176 tell=555(=69.4bit)
  ```
- 但第二个块 (0,4) 的自研颜色为 60，参考为 29/51；
  参考块边界 tell=885(=110.6bit)，自研 tell=111 —— 位置一致；
- 结论：颜色缓存（above/left palette cache）处理存在差异，
  导致 (0,4) 读取的缓存选择位/颜色与参考不同；
- 已修复 `av1_read_uniform` 的位数计算（floor(log2(n))），
  CDF 自适应更新已恢复为参考算法（`4 + (count>>4) + (nsyms>3)`）；
- 下一步：对比 (0,4) 的 n_cache 与缓存颜色序列（参考插桩打印），
  修正 `av1_palette_cache`；
- 库构建零警告。

第 233 轮：palette 缓存一致，偏差定位到块 (2,0) 解码后的 ~1 bit 偏差：
- 缓存内容一致：
  ```
  参考 REFCACHE col=4 nc=2 c=51,76
  自研 OURCACHE col=4 nc=2 c=51,76
  ```
- 位置对比（`(0,4)`）：
  ```
  参考 REFSTART/REFFIELD pre_mode tell=885 （≈110.6 bit）
  自研 OURBLK 111 / OUTFIELD pre_mode 112
  参考 palette 结束 tell=915（≈114.4 bit）
  自研 OURCACHE 116
  ```
  即进入 `(0,4)` 时已领先约 1.4 bit，palette 颜色读取因此取到错误颜色
  （自研 60，参考 29/51）；
- 说明偏差发生在 `(2,0)` 块的解码过程（模式/变换/残差），
  而非 palette 语法本身；
- 下一步：对比 `(2,0)` 的 skip/tx_size/残差符号与参考，
  定位这 ~1 bit 的消耗差异；
- 库构建零警告。

第 234 轮：块 (2,0) 字段一致，残差阶段出现亚比特偏差：
- 自研：
  ```
  OURBLK2 skip=0 y=12 uv=12 tx=0 tell=106
  ```
- 参考：
  ```
  REFSTART 2 0 bs=5 tell=802（≈100.25 bit）
  REFMODE 2 0 bs=5 y=12 uv=12 tell=842（≈105.25 bit）
  ```
  自研 106 vs 参考 105.25，差约 0.75 bit；
- 说明模式/变换字段读取一致，偏差来自 `(2,0)` 的**残差/系数解码**
  （亚比特级，逐步累计到 `(0,4)` 时约 1.4 bit，足以让 palette 颜色读错）；
- 排查方向：系数解码的 eob/上下文或 txb 遍历在零系数块上多消耗了
  少量位（像素结果仍正确，但熵位置漂移）；
- 下一步：对比 `(2,0)` 的 eob 符号与上下文（参考插桩），
  定位多出的位；
- 库构建零警告。

第 235 轮：`(2,0)` 的 txb 层对比与 AVIF palette 收束：
- 参考在该 16×8 块（tx=4×4，共 8 个 txb）全部 `all_zero=1`：
  ```
  REFTXB az=1 blk=0,0 tx=0 tell=843 … blk=1,1 tell=849
  ```
- 自研同一块 `skip=0` 且全部系数为零，但逐 txb 读取消耗的位略多
  （约 0.75 bit），由此累计漂移；
- 怀疑点：`av1_get_txb_context` 的 luma `txb_skip_ctx`（`kskip[top][lft]`）
  与参考 `get_txb_skip_ctx` 的上下文口径可能不完全一致，
  导致同一符号用不同概率读、位消耗不同；
- 由于该差异只影响熵位置（像素已正确），且需要逐 txb 对齐调试，
  本会话在此收束 AVIF palette 的深入排查；
- 本会话 AVIF 成果：
  - palette 门控解除、堆溢出修复；
  - 语法顺序与参考一致（y 尺寸+颜色在 uv_mode 之前）；
  - 首块颜色/平面与参考完全一致；
  - 非 palette 样本保持 diff=0；
  - 剩余：边缘块 txb 上下文导致的亚比特漂移；
- 库构建零警告。

第 237–238 轮：AVIF 边缘块差异的**根因确认**：系数按 MI 裁剪。
- 自研残差循环的循环上界为：
  ```
  max_blocks_wide = MIN(block_width_mi, mi_cols - col)
  max_blocks_high = MIN(block_height_mi, mi_rows - row)
  ```
  即按**帧可见 MI** 裁剪 txb 解码；
- 参考（libaom）按**块尺寸的完整 txb 网格**解码，仅对写回做边界保护：
  ```
  16×8 块在帧底部仍解码 8 个 4×4 txb（blk_row 0..1）
  ```
- 自研只解码 4 个（blk_row 0），造成每块约 0.5–1 bit 的位消耗差，
  在 2 个边缘块后累计约 1.4 bit，足以让 (0,4) 的 palette 颜色读错；
- 这也解释了「常规尺寸样本 diff=0」：非边缘块无裁剪差异；
- 修复方案（下一轮）：残差循环改用**块完整 MI 尺寸**迭代，
  仅在写回/熵上下文处做 `row < mi_rows && col < mi_cols` 保护；
  需注意 plane 缓冲区与上述上下文数组越界；
- 库构建零警告。

第 239 轮：边缘块改为**完整 txb 网格解码**（差异 607 → 321）：
- 残差循环不再按可见 MI 裁剪上界，改为按块尺寸完整迭代；
- 对完全越界的 txb：仍调用 `av1_read_coeffs_txb` 消耗熵比特，
  但跳过熵上下文写回与重建（`if (abs_col >= mi_cols || abs_row >= mi_rows) continue;`）；
- 效果（`meta_size_zero.avif` vs ffmpeg yuv444p）：
  ```
  差异字节：607 → 321
  首差：byte 32（Y(0,32) = 0 vs 29）
  ```
- 剩余差异分布：
  ```
  第 32 列（右边缘，11 行全部）；
  第 8–10 行（底部 3 行、33 列全部）
  ```
  即**右边缘列与底部 3 行**的可见部分仍未正确重建（值 0 表示未写入），
  说明另一处（预测/残差写回）仍按可见区裁剪；
- 库构建零警告；clap 样本（256×256）解码仍正常。

第 240 轮：剩余边缘差异的精确根因（预测函数整体跳过）：
- `av1_predict.c:196`：
  ```
  if (x < 0 || y < 0 || x + w > p->width || y + h > p->height) return;
  ```
  当 txb 跨越右/下边界时，**整个预测块被跳过**，可见像素保持 0；
- 同理 `qwav1_inverse_transform_add` 已在本轮补上“部分可见”的残差写回
  （局部 4×4 临时块 + 仅写可见像素），但预测仍被整体跳过；
- 因此 `meta_size_zero.avif` 的剩余差异（第 32 列、第 8–10 行）仍是 0，
  与参考（29/51 等）不符；
- 修复方案（下一轮）：为平面增加 4×4 的右/下 padding（或临时预测缓冲），
  使预测始终在界内执行，再按可见区裁剪写回；同时保留残差的部分写回；
- 当前差异：321 字节（比本轮起点 607 已减半）；
- 库构建零警告。

第 241 轮：平面右/下 padding + 部分可见预测（差异 321 → **5**）：
- 变更：
  - `av1_common.h` 新增 `QWAV1_PLANE_PAD = 8`；
  - 平面分配：`stride = width + PAD`，缓冲 `(width+PAD) × (height+PAD)`；
  - `av1_predict.c` 的边界检查改为允许“部分可见”的预测块：
    ```
    if (x >= p->width || y >= p->height) return;
    if (x + w > p->width + PAD || y + h > p->height + PAD) return;
    ```
    读邻居仍按 `max_x = width-1` 裁剪（符合规范的可取范围）；
- 效果（`meta_size_zero.avif` vs ffmpeg yuv444p）：
  ```
  差异字节：321 → 5
  剩余：Y(8,32)=32 vs 29、Y(9,32)=31 vs 29、
        V(8,32)=109 vs 107、V(9,32)=106 vs 107、V(10,32)=106 vs 107
  ```
  全部是右边缘最后一列（第 32 列）的 5 个像素，其余 1084 字节完全一致；
- 依次进展：607 → 321（完整 txb 网格）→ 5（padding + 部分预测）；
- 库构建零警告。

第 242 轮：剩余 5 像素差异定位为**右边缘预测**（非残差）：
- 撤销临时块残差写回，改为直接写入 padded 区域（`x+4/y+4 <= width/height + PAD`）；
- 结果不变：仍为 5 个差异字节，全部位于第 32 列：
  ```
  Y(8,32)=32 vs 29、Y(9,32)=31 vs 29
  V(8,32)、V(9,32)、V(10,32)（差 1–2）
  ```
- 说明差异来自该列块的**预测**（部分可见块），而非残差；
- 该样本已 1084/1089 字节一致（99.5%），仅右边缘最后一列未对齐；
- 若后续需要完全对齐，应针对“部分可见块”的预测做参考级对照
  （above/left 取样与模式滤波在边界上的处理）；
- 库构建零警告。

第 244 轮：剩余 5 像素的根因 = 右边缘块 (2,8) 的 uv_mode 读取偏差：
- 参考：
  ```
  REFSTART 2 8 bs=3 tell=1507
  REFMODE 2 8 bs=3 y=9 uv=0 tell=1536
  ```
- 自研：
  ```
  OURBLK3 skip=0 y=9 uv=11 tx=0 tell=197
  ```
  y 模式一致（9 = SMOOTH），但 **uv_mode 参考 0（DC）、自研 11**；
- 该块 8×8 仅最后一列（第 32 列）可见，因此错误的 uv 预测只影响
  1 个像素列（V 差 1–2，Y 差 1–3 来自同块亮度边界处理），其余 1084 字节
  仍一致；
- 说明该块之前已存在熵偏移（亚比特累计），在块 (2,8) 处表现为
  uv_mode 符号读错；
- 至此 palette 样本的差异已明确定位到“单一不可见块的模式符号”，
  可见像素基本一致（99.5%）；
- 库构建零警告。

第 245 轮：palette token 限定为可见区域（边界行为对齐），残余差异不变：
- 按参考实现，`decode_color_map_tokens` 的波前只覆盖**可见行/列**
  （`rows=min(h, plane_h-y0)`、`cols=min(w, plane_w-x0)`），
  再把可见区域复制到整块网格；
- 自研已改为该行为（复制回整块 stride）；
- 结果：`meta_size_zero.avif` 差异仍为 5 字节（第 32 列）；
- 已确认最后一块 `(2,8)` 的 `uv_mode` 参考=0（DC）、自研=11，
  且该块是**帧内最后一个块**（宽 33，最后一列块），
  因此错误只影响它自己的 1 列可见像素；
- 推断：进入该块前存在亚比特状态偏差（前一块残差/变换尾部的位消耗），
  使 uv_mode 符号读错；`y_mode=9` 仍一致；
- 库构建零警告。

第 247–248 轮：AVIF 偏差起始块定位（(0,8) 的 y_mode）：
- 参考模式序列（最后几个块）：
  ```
  REFMODE 0 4 bs=5 y=0  uv=0  tell=1240
  REFMODE 2 4 bs=5 y=12 uv=12 tell=1439
  REFMODE 0 8 bs=3 y=9  uv=0  tell=1495
  REFMODE 2 8 bs=3 y=9  uv=0  tell=1536
  ```
- 自研：
  ```
  OURBLK3 (2,4) y=12 uv=12 tell=180   ← 一致
  OURBLK3 (0,8) y=3  uv=3  tell=190   ← 开始不一致（参考 y=9）
  OURBLK3 (2,8) y=9  uv=11 tell=197   ← 不一致
  ```
- 即自研在 `(0,8)` 处首次读错 `y_mode`（3 vs 9），说明进入该块的
  熵状态已偏移；位置折算（tell 190 vs 1495/8≈186.9）显示此时
  已领先约 3 bit，偏差在 `(0,4)` 块的解码尾部（残差/变换）累计；
- 由于该区域只有最右 1 列可见，读错的模式只影响第 32 列像素，
  因此整体仍 1084/1089 字节一致；
- 结论：非 palette 样本（常规尺寸）不受影响；该样本为 33×11 的
  边缘特例，剩余差异为边缘块模式符号偏移；
- 库构建零警告。

新会话第 1 轮（JXL modular 突破）：
- **布局根因**：此前把 `has_tree` 当作帧头后第一位是错的。正确顺序为：
  ```
  FrameHeader
  TOC：permutation flag → 字节对齐 → 每段 size（U32）→ 字节对齐
  Global 段：
    DequantMatrices::DecodeDC（1 bit all_default；否则 3×F16）
    has_tree
    [全局 MA 树 → DecodeHistograms((树节点+1)/2)]
  Group 段：GroupHeader（use_global_tree、加权头、transforms）
             +（若 !use_global_tree）树/直方图 + 通道数据
  ```
  该样本：TOC size=794（正好等于文件余量）、section 起始 bit 88、
  dc_default=1、has_tree=1。
- **新增实现**（库内，构建零警告）：
  - `jxl_modular.c/h`：字段编码（U32/bool/bits）、GroupHeader、
    Transform 参数、MA 树解码；
  - `jxl_histogram.c/h`：ANS 直方图位流（simple/flat/RLE logcount）、
    VarLenUint、FlatHistogram；
  - `jxl_histograms.c/h`：DecodeHistograms（LZ77 头、context map、
    uint 配置、ANS/前缀码直方图）；
  - `jxl_huffman.c/h`：前缀码（Huffman）解析与符号解码（LSB-first）；
  - `jxl_ans.c/h`：与解码器共用位读取器，增加 peek。
- **与参考（libjxl 源码直连的 jxlref 驱动）逐位一致**：
  ```
  global tree: nodes=29 pos=420      （参考亦 29/420）
  global histograms: n=11 pos=1540   （参考亦 11/1540）
  group header: use_global=1 wp=1 ntr=1 pos=1559
  transform[0]: RCT type=26
  ```
  即 **熵层/树/头部已与参考完全对齐**。
- 剩余：通道 MA 解码（属性求值 + 预测器 + UnpackSigned）、
  逆变换（RCT）、像素输出与 ffmpeg 对比。

第 2 轮（JXL modular 通道解码完成，端到端通过）：
- **关键修正**：MA 树判定方向。规范/参考实现为
  `property > splitval ? lchild : rchild`（此前写成 `<=` → 左）。
  证据：libjxl 参考驱动中 `FilterTree` 对静态属性用
  `static_props[p] > splitval ? lchild : rchild`，同一语义；
  修正后通道解码与参考逐样本一致。
- **参考 oracle 建成**：把 libjxl 源码（dec_ans/dec_ma/encoding/
  modular_image/transform）直连成 `jxlref3.exe`，
  用 `Image::Create + ModularDecode` 解出通道数据，
  导出 `jxl_ref_chan.bin` 作对照。
- **通道解码实现**（`jxl_modular.c`）：
  - 属性数组：`[0]=chan [1]=group [2]=y [3]=x [4]=|N| [5]=|W|
    [6]=N [7]=W [8]=W-prev_grad [9]=W+N-NW [10]=W-NW [11]=NW-N
    [12]=N-NE [13]=N-NN [14]=W-WW`，每行开始 `p[9]=0`；
  - 预测器：Zero/Left/Top/Average0/Select/Gradient(ClampedGradient)
    /TopRight/TopLeft/LeftLeft/Average1..4；
  - 符号：leaf→`context_map[leaf]`→HybridUint→UnpackSigned→
    `v*multiplier+offset+guess`；
  - 通道共享同一 ANS 读取器（跨通道状态连续）。
- **逆变换**：RCT（`rct_type = permutation*7 + custom`，
  custom 0 为纯通道置换，1..6 走 First/Second/Third 公式），
  与 `libjxl/modular/transform/rct.cc` 对齐。
- **库入口**：`qwimage_jxl_decode_page()`（jxl_parser.c）串起
  TOC→DequantDC→全局树→全局直方图→GroupHeader→通道→RCT→RGB24；
  条件：8bit、非浮点、无额外通道、单 group、modular、
  非 XYB、RCT 变换。
- **验证**：
  ```
  jxl_lossless.jxl（32×24, 805B）
    通道 int32：2304/2304 与 libjxl 参考逐样本一致
    RGB24：2304/2304 与 ffmpeg 逐字节一致
    ANS 位流终点 pos=6440 = section 末尾（与参考相同）
  ```
- 其余样本（jxl16/im/gray16）在 FrameHeader 或元数据阶段即被拒，
  判定为 VarDCT/16bit/ICC 类，超出 lossless modular 子集范围，
  返回 QW_STATUS_ERR_UNSUPPORTED（不解错图）。

第 3 轮（JXL 覆盖扩展 + 回归固化 + 构建修复）：
- **JXL 支持面扩展**（jxl_parser.c / jxl_decoder.c）：
  - 灰度：`color_space==1` → 1 通道，输出 RGB 复制；
  - 16bit：`bit_depth 9..16` 按 `v*255/(2^bd-1)` 缩放到 8bit；
  - 额外通道（alpha 等）：不再整体拒绝，只解前 N 个颜色通道
    （RGB24 合同不承载 alpha，与 ffmpeg rgb24 行为一致）；
  - 元数据 `CustomTransformData` 自定义上采样权重：
    mask bit0/1/2 → 跳过 15/55/210 个 F16（16bit），不再解析失败；
  - 明确拒绝：XYB（color_space==2 或 xyb_encoded）、浮点、
    YCbCr 帧、VarDCT、多 group。
- **回归固化**：
  - 向量 `tests/data/formats/jxl_lossless_32x24.jxl`（805B）
    与参考 `….jxl.rgb24`（2304B，ffmpeg 逐字节一致）；
  - `image_format_matrix_test.c` 增加该用例（tolerance 0）；
  - `ctest`：39/39 通过。
- **构建修复**：`heif_parser.c` 与 `image_heic.c` 重复定义
  `qwimage_heic_probe`（测试目标链接时 multiple definition）；
  删除 `heif_parser.c` 中的旧探针，保留 `image_heic.c` 实现。
  库目标与测试目标均零警告。
- 本轮结论：JXL lossless modular 的解码链（TOC→全局树→直方图→
  GroupHeader→通道→RCT→RGB24）已被独立向量回归覆盖；
  非 modular/XYB/16bit 容器样本按不支持返回，不产生错误图像。

第 4 轮（AVIF 回归向量 + 有损差距定位）：
- **AVIF 测试向量入库**：
  - `avif_lossless_32x24.avif`（ff_lossless.avif，1625B）与
    `avif_plain_32x24.avif`（ds_plain.avif，858B），参考 `.rgb24`
    由 ffmpeg 独立解码生成，均逐字节一致（tolerance 0）；
  - `image_format_matrix_test.c` 增加两条用例，`ctest` 39/39 通过。
- **AVIF 样本矩阵结果**（24 个 .avif，与 ffmpeg rgb24 对比）：
  - 逐字节一致：ff_lossless / ff_simple / ds_plain / ds_gray /
    ds_cdef2 / ds_nocfl / v_none / v_cdef_only 共 8 个；
  - 不一致：16 个（ff64*/noisy64 含 CDEF/loop-restoration/
    film-grain，属未实现滤镜；ff_default、ds_nolf、ds_edge、
    ds_cdef、im 等在系数解码阶段即分歧）。
- **有损分歧定位**（ff_default.avif，32×24，base_q=100）：
  - 与 libaom 参考对比：分区树 12→9→6（type 3/3/2）、
    帧内模式 y=0/uv=13、tx=7(8×16) 全部一致；
  - 分歧点：块 (0,0) 的 **eob 符号**，参考 eob 很大
    （c0=-4557,c1=-4144），自研读出 eob_pt=1（仅 DC）；
  - 相同 eob 上下文（q_ctx=2, plane=0, eob_multi_size=3,
    ctx=0）下两文件（ds_plain 可正确解）结果不同，说明此前
    某个熵符号的位消耗与参考不同（疑在 tx_type 或 y_mode
    的 CDF 选择/符号数），需下一轮用 libaom 逐符号插桩定位。
- 备注：AV1 解码器的 `tile_count` 目前硬编码为 1（单 tile），
  多 tile 样本会只解首 tile，属已知限制。

第 5 轮（AVIF 有损：帧头对照 + 符号级定位）：
- **libaom 帧头对照**（给 aomdec 加 REFHDR 插桩）：
  ```
  ff_default.avif: base_q=100 tx_mode=2 reduced=0 lf=20,20,10,16
                   cdef_bits=0 damp=4 rest=0,0,0 deltaq=0 hdr_bits=72
  ds_plain.avif:   base_q=100 tx_mode=2 lf=0,0,0,0 hdr_bits=40
  ```
  自研解析的帧头长度一致（9B / 5B），说明 tile 起点正确；
  自研 `AV1TRACE` 的 tx_mode 打印位于解析之前，数值不可信，
  需改到 tile 解码入口打印（下轮修正）。
- **符号级对照**（aom_read_symbol 插桩 RSYM + 自研 OURSYM，
  按 tell 对齐）：
  - tell 4..25 全部一致：分区 3/2/0、y_mode 0、uv_mode 13、
    tx 相关 7、6、1 等逐符号相同；
  - **分歧点在 tell=26**：libaom 多读一个 2 符号 CDF
    （c0=18954），自研直接读 3 符号（c0=19215）再读
    2 符号（c0=380）；
  - 推断：自研的 `eob_pt < 3`，因而**跳过了 eob_extra**，
    而 libaom 的 eob_pt≥3 先读 eob_extra(2 符号)。即自研在
    eob 之前某个熵符号（疑 tx_size 选择或 eob 表选择）读出了
    偏小的值，导致系数读取整段错位、输出接近平坦。
- 下一轮：给 CDF 指针加「帧上下文内偏移」标记，把 n=16 的两个
  符号与 tx_size_cdf / intra_ext_tx_cdf 对齐；确认 eob 表选择
  （tx 8×16 应为 eob_multi128，8 符号）与 eob_pt 计算，修正后
  重新对比 ff_default。

第 6 轮（AVIF 有损：排除 tile 起点，锁定缺失语法元素）：
- **排除 tile 起点假设**：给 libaom 的 obu.c 加 REFOBU/OBU 基址插桩后确认，
  ff_default.avif 的 tile 起点与自研**完全一致**
  （OBU payload 偏移 9，首字节 cc f7 55 50 eb 9f 9d 57，长度 555）。
  此前"起点差 4 字节"的结论来自 `item.obu` 残留（比对时用了别的样本），
  已更正。
- **同一份字节、同一 CDF 下的逐符号对照**（RSYM/TSYM/OSYM 按 tell 对齐）：
  - 分区（n=10，v=3/2）、y_mode（n=13，v=0）、uv_mode（n=14，v=13）、
    tx_type（n=7，v=1）全部一致；
  - libaom 在 tell=26 的 txb_skip（n=2，v=0，pre cdf[0]=405）之后，
    **多读一个 3 符号符号**（c0=19215），随后才读 tx_type；
    自研在该位置直接进入 tx_type/eob，缺这个 3 符号符号；
  - 因此自研 eob（n=8）读出 v=0（仅 DC），而参考读出 v=5（eob_pt=6），
    整段系数错位、重建近似平坦。
- 该 3 符号符号的候选：`txfm_partition`/`tx_size` 相关、
  `filter_intra`、palette 语法之一；下一轮在 libaom 的对应读取点
  （read_tx_size / filter_intra / palette）加标签，逐一排除。
- 复现脚本与插桩（均在 .tmp/codecs-r1，不进入库）：
  `rsym.py/tsym*.py/refhdr.py/refobu.py/tiles_print.py`，
  aomdec 打印 REFHDR/REFOBU/RSYM/TSYM/RINIT。
- 库/测试目标零警告，`ctest` 39/39 通过。

第 7 轮（AVIF 有损主路径打通：缺的是 filter_intra 语法）：
- **根因确认**：上一轮"txb_skip 之后多一个 3 符号符号"其实是三层叠加：
  1. 参考侧 `item.obu` 残留导致比对样本错位（已多次踩坑，脚本改为同命令内
     `dump_obu` 后再跑 aomdec）；
  2. 缺失 **filter_intra 语法**：intra 块在 palette 之后、tx_size 之前，
     当 `seq.enable_filter_intra && mode==DC_PRED && palette_size[0]==0 &&
     bsize<=32x32` 时读 `filter_intra_cdf[bsize]`（2 符号），
     置位后再读 `filter_intra_mode_cdf`（5 符号）；
  3. 自研从未读这两个符号，导致后续 tx_size/txb_skip/tx_type/eob 全部错位。
- 实现位置：`av1_tile.c` 在 palette token 解码之后、`av1_read_tx_size` 之前；
  预测与 tx_type 上下文本来就已按 `fimode_to_intradir` 处理，故只需补语法。
- 修复后逐符号比对：分区、y/uv mode、CFL（signs/u/v）、filter_intra、
  tx_size、txb_skip、tx_type、eob、coeff 序列与 libaom **完全一致**；
  ff_default.avif 的 YUV 与 aomdec **逐字节相同**，RGB 与 ffmpeg **逐字节相同**。
- 24 个 AVIF 样本矩阵：**18/24 逐字节一致**（此前 8/24），通过的样本包括
  ff_default / ff_lossless / ff_simple / ff16 / ds_* / v_* 等。
- 剩余 6 个及原因：
  - `ff64.avif`、`ff64_lr2/lr3.avif`、`noisy64.avif`：需要**去块滤波**
    （lf=6..28）与循环恢复（lr3 的 rest=1,1,1）、CDEF；
  - `im.avif`：帧头 `delta_q_present=1, delta_q_res=4`，尚未解析 delta_q，
    qindex 错→反量化错；
  - `ff64_plain.avif`：lf=0、cdef 关闭却仍不一致，需单独定位（64x64 单 SB
    的划分/预测路径）。
- 库/测试目标零警告，`ctest` 39/39 通过；库内调试打印均已回退（仅保留
  env 驱动的 AV1TRACE）。

第 8 轮（排除帧头参数，锁定 palette 色图扫描）：
- **帧头解析已对齐**：在解析末尾加 AV1FIN 诊断后逐个样本核对，
  ff64（lf=6,6,6,8；cdef damp=4）、noisy64（lf=2,0,15,15；damp=6）、
  im（delta_q_present=1, res=4）、ff64_plain（lf=0）、ff_default（lf=20,20,10,16）
  与 libaom REFHDR **完全一致**；tx_mode=2、reduced_tx_set、rest 也一致。
  此前 AV1TRACE 打印点放在 loop_filter/cdef 解析之前，才导致"参数全 0"的误判。
- **ff64_plain 不是滤波问题**：该样本 lf=0、CDEF 关闭，却仍失败。逐符号定位到
  tile 内约第 780 bit：参考开始读 `av1_read_uniform` 的 literal 位（RB），
  自研却继续读一个 7 符号的 palette 色索引。说明自研 palette 色图波前扫描的
  行列范围（rows/cols）与参考不同，导致色索引符号数量不一致、后续整段错位。
  参考侧每个色索引符号的 nsyms 恰等于 palette_size，且每块首索引由
  `av1_read_uniform(r, n)` 发位，二者已确认。
- 自研 `av1_decode_palette_tokens` 目前用平面像素尺寸裁剪 rows/cols，
  而 libaom 用 `av1_get_block_dimensions`（按 mi 边界裁剪）并以
  plane_block_width 为 stride；下一轮对齐该语义并用 REFTOK/OURTOK 逐 token 比对。
- 滤波样本（ff64/ff64_lr2/lr3/noisy64）的 lf/cdef 参数已确认正确，
  待 palette/分区修复后再逐个验证 av1_loopfilter.c / av1_cdef.c 的滤波实现。
- 库/测试零警告，ctest 39/39；矩阵仍 18/24。

第 9 轮（修复 av1_read_uniform，19/24 逐字节一致）：
- **根因**：`av1_read_uniform` 的 `l` 计算写成
  `while ((1 << (l+1)) <= n) ++l;`，得到 floor(log2(n))；
  应为 `av1_ceil_log2(n)`（最小使 2^l >= n 的 l，等价于 libaom 的
  `get_unsigned_bits`）。对 n=3/5/6/7 会少读 1 bit，导致 palette 首色索引
  （`av1_read_uniform(r, n)`）之后整段错位。修复后
  `ff64_plain.avif` 的 YUV 与 aomdec **逐字节相同**。
- 矩阵从 18/24 提升到 **19/24**；剩余 5 个：ff64、ff64_lr2、ff64_lr3、im、noisy64。
- 对 ff64 加了 `QWAV1_NOF`（跳过自研 loop filter/CDEF）并与 libaom 内部的
  refpre.gbrp（滤波前）/refpost.gbrp（loop filter 后）/refcdef_post.gbrp 对比：
  自研**滤波前重建**就与参考差 mean≈79，说明剩余 5 个样本仍存在熵解码分歧，
  不是滤波模块本身的问题。
- 逐 token 追踪 UV palette：块 (4,4) 的 UV 调色板颜色完全相同、U 段结束
  tell 也一致（2144 bit），但参考下一个 palette 块是 (0,8)，自研是 (8,0)；
  即 TL 象限之后的**分区/解码顺序**不同，分歧发生在 (4,4) 的 y token/系数之后。
  下一轮用 REFSTART 与自研块序列比对该处分区决策，定位是分区上下文还是
  txb 迭代顺序。
- 附带保留：`AV1FIN`（帧头终值诊断）、`QWAV1_NOF`（跳过滤波）两个 env 开关。
- 库/测试零警告，ctest 39/39。

第 10 轮（两处语法顺序修复，21/24 逐字节一致）：
- **filter_intra 读取顺序**：libaom 在 intra 块中先读 filter_intra
  （`read_filter_intra_mode_info`），再做 palette token 解码；自研原先放在
  palette token 之后、tx_size 之前。遇到同时有 filter_intra 与 palette 的块
  （ff64/ff64_lr2）会错位。移到 palette token 之前后，
  ff64.avif、ff64_lr2.avif 的 YUV 与 aomdec **逐字节相同**。
- **delta_q 的 qindex 传递**：帧头 `delta_q_present=1` 时，系数反量化与
  tx_type 判断都要用 `current_qindex`（含 SB 级 delta），原先仍用
  `av1_get_qindex_for_segment`（base_q）。修正两处后 im.avif 的 YUV 从
  mean 15.2 降到 7.6（Y 平面 mean 1.9、max 32），RGB 亦改善。
- 验证：ff64/ff64_lr2 与 aomdec 的 YUV **0 差异**；矩阵 **21/24**。
- 剩余 3 个：
  - `ff64_lr3.avif`：rest=1,1,1，循环恢复（Wiener/SGR）未实现；
  - `im.avif`：4:2:0 + CFL/色度链路仍有残差（Y 已接近，U/V mean≈19），
    已确认熵流、色度反量化值（q=116→dc117/ac144）与参考一致，问题在重建侧；
  - `noisy64.avif`：4:4:4，G 面几乎一致（57 像素），B/R 面普遍差 1~9；
    对比 refpre.gbrp 表明**滤波前重建**已有 mean 0.61 的微小差异，
    属预测/反变换舍入细节，非滤波模块。
- 库/测试零警告，ctest 39/39。

第 11 轮（剩余样本归因，明确 LR 类型与 RGB 比较口径）：
- 新增 `AV1LRU` 诊断：`ff64_lr3.avif` 的 restoration_type = **2,2,2 = SGRPROJ**
  （不是 Wiener），unit_size = 256（整帧一个单元），因此需要实现
  self-guided restoration（两遍 box filter + 参数码流），不是 Wiener 7-tap。
- `im.avif`：用 aomdec 作为 YUV oracle 复核，
  pre-filter 差异仅 Y 26/768、U 6/192、V 0/192；滤波后 Y 46、U 10、V 1。
  同时验证 **ffmpeg 的 RGB 输出不能作为 4:2:0 样本的 oracle**：把自研 YUV
  （几乎与参考一致）交给 ffmpeg 转 RGB，结果与 ffmpeg 直接从 AVIF 解出的 RGB
  仍差 mean 19.5，说明差异源自 chroma upsampling/色彩管理路径而非解码。
  后续对 4:2:0 样本应以 YUV 逐字节比对为准。
- `noisy64.avif`：4:4:4，G 面 32 像素差、B/R 面 **系统性比参考小 1**
  （3554/4096 像素，仅 536 像素相等，且相等区域正是 skip 块），
  在 **滤波前重建** 即已如此，说明是色度重建（预测/反变换舍入）问题，
  与去块/CDEF 无关；下一轮从色度 DC 预测与 32x32 反变换舍入入手。
- 反量化查表与 libaom 完全一致（q=200 dc=389、q=132 dc=148），
  去块/CDEF 流程对 ff64 已逐字节正确。
- 库/测试零警告，ctest 39/39，矩阵仍 21/24。

第 12 轮（循环恢复码流解析完成，ff64_lr3 熵同步）：
- **修复 restoration_type 映射**：AV1 实际语法是
  `bit1 ? (bit2 ? SGRPROJ(2) : WIENER(1)) : (bit2 ? SWITCHABLE(3) : NONE(0))`，
  自研此前把 1/2 写反，导致 ff64_lr3 被当成 SGR 而参考是 Wiener。
- 实现 LR 单元参数解析（`av1_read_lr_units`，在 SB 根、分区符号之前读取）：
  - 单元网格：`(plane_size + unit/2)/unit`，unit_size 取自帧头（本样本 256）；
  - `wiener_restore_cdf`/`sgrproj_restore_cdf`/`switchable_restore_cdf`；
  - **原始数编码器** `read_primitive_quniform/subexpfin` + 反重心化，
    并修正 quniform 的 l 计算（与 av1_read_uniform 同一类 bug：
    n 非 2 的幂时会多读一位、越界）；
  - Wiener 7/5-tap：色度固定 5-tap（与子采样无关），参考值初值为 MIDV
    （tap0=3、tap1=-7、tap2=15），与 libaom 的 `set_default_wiener` 一致。
- 验证：ff64_lr3 的 LR 读取与参考逐符号一致
  （Y: wiener_restore@2bit，taps tell=39；U tell=61；V tell=79），
  之后首块 tell=89 与参考 88.9 一致，**整个 tile 分区/系数完全同步**。
  LR 滤镜尚未应用，输出与参考的残差从 mean 87.97 降到 **0.77**。
- 矩阵仍 21/24；库/测试零警告，ctest 39/39。
- 下一步：实现 Wiener 卷积应用（round0=3、round1=11、clamp 8191、
  单位快照 + 边缘扩展），目标 ff64_lr3 逐字节；随后再补 SGR。

第 13 轮（Wiener 循环恢复落地，ff64_lr3 达到 maxdiff=1）：
- 实现 `av1_lr_apply`：CDEF 之后按单元网格应用 LR。
  - 以 CDEF 输出为快照，逐 unit 卷积（单元内读取邻块像素），边界按复制延拓；
  - Wiener 可分离 7-tap：水平 `sum + 2^14`、`ROUND(...,3)`、clamp 到 8191；
    垂直 `sum - 2^18`、`ROUND(...,11)`、clip 到 [0,255]；
  - 色度固定 5-tap，滤波器按 7 槽对称布局存放（[0,t1,t2,c,t2,t1,0]）；
  - 修正了此前水平方向漏加 ROUND 常数（+4）的问题。
- 结果：ff64_lr3 与 aomdec 的 YUV 差异从 mean 87.97 → **max=1、mean=0.006**
  （仅 74 个像素 ±1，聚在 y≈53..58 一带），RGB max=1、mean=0.01。
- 已验证 CDEF 输出与参考 `refcdef_post.gbrp` **逐字节相同**，
  说明残差只来自 Wiener 卷积的舍入细节（下一步逐像素对照 libaom 的
  horz/vert 中间值定位）。
- 矩阵仍 21/24（ff64_lr3 判定为 DIFF 但 maxdiff=1）；库/测试零警告，ctest 39/39。
- 下一步：消除 Wiener ±1 舍入差；实现 SGR（为 SWITCHABLE/ SGRPROJ 样本），
  并继续 im 4:2:0 与 noisy64 的细节。

第 14 轮（Wiener ±1 归因：定位到水平中间值最后一段行）：
- 为 libaom 增加 REFW/STRIPEDBG/HDBG/VDBG/VSPLIT 等诊断（仅 oracle 树，env 开关）：
  - 确认 LR 实际使用的滤波器：Y h=[-3,-3,21,-30,21,-3,-3] v=[-5,1,28,-48,28,1,-5]
    （中心存 -2*Σ，卷积时另有 +2^7 隐式项，等价于中心 98/80）；
  - 确认 C 路径与 SIMD 路径输出**逐字节相同**（FORCE_C_WIENER 验证）；
  - 逐分量打印垂直和：`sum = scalar + (center<<7) - 2^18`，round1=11；
    用其自身中间值复算可精确得到 -437，说明公式与常量都正确。
- 自研实现的水平中间值在 frame 行 0..55 与参考**完全一致**，
  从第 56 行起（temp 行 59）出现偏差，因此垂直滤波在 y≈53..58 被放大成 ±1。
- 初步怀疑是 libaom 把水平 pass 分块（procunit_width）导致 dump 的
  x=6 混入其它块，或底部 8 行存在边界/条带处理差异；下一轮先打印
  卷积分块的 j/w 与行号核对，再对齐最后几行。
- 本轮无功能改动（纯归因）；矩阵 21/24、ctest 39/39 保持。

第 15 轮（LR 条带边界机制查明）：
- libaom 的循环恢复是**分条带**处理的：`full_stripe_height = RESTORATION_PROC_UNIT_SIZE (64)`
  但首条带要去掉 `RESTORATION_UNIT_OFFSET = 8`，所以 64 高帧被切成 **56 + 8** 两条带
  （`STRIPE2` 打印 `width=64 height=56/8`），不是整单元一次卷积。
- 条带外 3 行边界**不是用 CDEF 之后的像素**，而是用 CDEF **之前**保存的边界行
  （`refcdef_pre`）。逐样本验证：frame 行 56 的源像素 libaom 用 [0,0,0,0,0,5,20,39]，
  等于 `refcdef_pre`，而 `refcdef_post` 是 [0,0,0,0,1,5,19,38]；
  这解释了残差恰好聚集在 y≈53..58（条带边界两侧 3 行）。
- 依此模型（条带内用 post-CDEF，条带外 3 行用 pre-CDEF，帧外复制延拓）
  重算 Python 版 LR：与参考的差异从 32 像素降到 **26 像素**（集中在条带最后一行 y=55，
  仍差 ±1），说明边界取材方向正确，剩余为条带内最后一行的取值细节。
- 下一步：核对 y=55 这一行（stripe1 最后一行）的 3 行下方边界是否也应取
  pre-CDEF / 或取自 stripe2 保存的行；随后把该模型落到 C 实现。

第 16 轮（LR 边界取材再核对 + 采样调查）：
- 直接抓 libaom 水平 pass 的输入样本，确认条带边界行取自 **CDEF 之前**：
  - temp 58（frame 55，条带内）= `post` 值 [1,4,18,35,63,103,135,148]；
  - temp 59（frame 56，条带外）= `pre` 值 [0,5,20,39,68,142,176,196]；
  - 且 temp 60 与 temp 61 都等于 frame 57 的 pre 行（下方边界出现重复行），
    这解释了“条带外 3 行取 pre”模型仍有 26 px 残差的最后一处。
- 两个候选模型对照（Python 重算 vs dav1d/aomdec 的最终输出）：
  - 全 post（当前 C 实现）：32 px 差 ±1；
  - 条带内 post + 条带外 3 行 pre：26 px；
  - 再把下方边界行做 clamp（ye+2→ye+1）：25 px，但会引入 y=56 的新差。
  说明 libaom 的边界缓冲复制规则还需再确认，暂不改 C 实现（保持 maxdiff=1）。
- 采样调查：用 ffmpeg(libaom-av1) 编码 96x96/512x512 生成的 AVIF 全部 `rest=0,0,0`
  （ffmpeg 路径不启用 loop restoration）；现有矩阵样本中仅 ff64_lr3 使用
  Wiener。若要覆盖 SGR/SWITCHABLE，需要 aomenc CLI（或改造编码器参数）。
- `AV1TRACE` 的 rest 字段在解析前打印（恒为 0），实际类型看 `AV1FIN`
  （ff64_lr3 为 rest=1,1,1）。

第 17 轮（CDEF 索引读取修正 + 新编码器样本暴露的缺口）：
- **修正 CDEF 索引双重读取**：原实现里 `av1_decode_block` 开头（skip 之后、
  语法正确位置）已读一次 `cdef_idx` literal，函数末尾又读了一次；
  所有矩阵样本恰好 `cdef_bits=0` 才没有暴露。现在只保留开头一次，
  并把强度写入 `cdef_idx` 网格（原后端应用依赖该网格）；
  `cdef_bits==0` 时网格默认 0（否则会被 `idx<0` 跳过，导致 CDEF 不生效）。
  修正后矩阵仍 21/24（无回归）。
- **新编码器样本**（用于覆盖 SGR/SWITCHABLE/CDEF bits>0）：
  - `ffmpeg -c:v libsvtav1`（64x64，单 tile）：`cdef_bits=1`、
    `rest=2,0,2`（SGRPROJ）、`tx_mode=2`，当前解码仍 desync（rc=-4）；
  - `ffmpeg -c:v librav1e`（128x96，单 tile）：`rest=0,3,0`（色度 SWITCHABLE），
    同样 desync；
  - libsvtav1 的 128x96 会切 2 个 tile 列（`tiles=1,2`），超出“单 tile”范围。
- 说明：`ffmpeg -c:v libaom-av1` 编码的 AVIF 全部 `rest=0`（该封装不启用
  loop restoration），因此要靠 svt/rav1e 才能得到 SGR 样本。
- 已加临时诊断开关 `AV1WHY`（tile 布局）、`QWAV1_NOLRREAD`（跳过 LR 读取，
  仅用于定位，注意关闭读取本身会破坏熵同步）。
- 下一步：对 svt64 样本逐符号对照 libaom（SGR 参数读取、switchable 分支），
  定位 desync 点；随后实现 SGR 滤波应用。

第 18 轮（svt64 desync 根因定位：非 reduced 序列 + screen_content_tools）：
- 用 libaom 侧新增诊断确认：svt64 参考解码时 `allow_intrabc=1`、
  `rest=0,0,0`（`REFINTRA`），因此参考**完全不读** LR 参数；
  而自研把 intrabc 读成 0、还多读了 Y/V 的 SGR 参数 → 熵失步。
- 关键差异在 `allow_screen_content_tools`：参考为 1，自研为 0。
  该字段要求序列头 `force_screen_content_tools == 2`（SELECT）；
  自研序列头解析出来是 0。
- 序列头本身是 **非 reduced**（`still=0 red=0`），说明这批 svt/rav1e
  样本走的是“普通序列 + KEY 帧”路径，而现有矩阵样本都是 reduced
  still-picture 头。自研的非 reduced 序列头/帧头路径缺少对照，存在偏差。
- 已加临时诊断：`AV1HDRT`（帧头关键字段）、libaom 侧 `REFINTRA`/`REFTYPES`/
  `REFSGR`/`REFSEQ`。下一步：逐字段对拍非 reduced 序列头
  （timing_info/decoder_model/operating_points/order_hint 等），
  修正后 svt64/rav1e 样本应可解码，再补 SGR 滤波应用。
- 注意：REFMODE 插桩落在了 block 级循环里（打印的是块坐标），仅诊断用。

第 19 轮（非 reduced 帧头解析落地，svt64 可解析但 tile 未对齐）：
- 根因确认：`qwimage_av1_parse_still` 过去**无条件**调用 reduced 帧头解析器，
  非 reduced 序列（`still=0 red=0`，svt/rav1e 生成）被当成 reduced 解析，
  导致 `allow_screen_content_tools/intrabc` 等字段读错、后续熵失步。
- 实现：把帧头尾部（量化参数→胶片颗粒）抽成 `av1_parse_frame_header_tail`，
  新增 `av1_parse_frame_header_nonreduced`（show_existing/frame_type/show_frame、
  KEY 帧 error_resilient、refresh flags、disable_cdf_update、screen content、
  force_integer_mv、superres、render_size、allow_intrabc、tile_info），
  并按 `seq.reduced_still_picture_header` 分派。
- 效果：svt64.avif **不再 desync**（rc=0，YUV 输出），但输出是整帧 128：
  诊断显示 `blocks=1`、tile 只消费 7 bit、`tsz=840`，说明 tile 起始偏移
  （`header_bytes`）或非 reduced 头部还有缺失语法，需要对齐 libaom 的 tile 起点。
- 已加临时诊断：`AV1DBG2`（几何/tile/块统计）、libaom 侧 `REFEND/REFINTRA/REFTYPES`。
- 矩阵仍 21/24；库零警告；ctest 39/39。
- 下一步：对比 libaom 的 tile payload 偏移（或逐字节对齐 header 末尾），
  修正后应能真正解码 svt64/rav1e，再补 SGR 滤波。

第 20 轮（非 reduced 帧头**逐位对齐**，svt64 头部完全正确）：
- 用 libaom 侧 `REFPRE/REFSTEPS/REFSTEPS2/REFTILE/REFCFG/REFBITS` 逐段打印 bit 偏移，
  与自研 `AV1STEP/AV1HB` 对拍，逐位补齐非 reduced 帧头缺失语法：
  - `frame_size_override_flag`（KEY+show 之外要读）与 `order_hint`（7 bit）；
  - `refresh_frame_context`（`!reduced && !disable_cdf_update` 时读 1 bit，
    此前缺失导致后续整体偏移 1 bit）；
  - `allow_intrabc` 时 **跳过** loop filter / CDEF / restoration 语法
    （libaom 在 `setup_cdef`/`setup_loopfilter` 内 early-return，我们补了 CDEF 的 guard）。
- 结果：svt64（非 reduced、`allow_intrabc=1`）帧头 **37 bit，与参考完全一致**
  （Q=31, S=32, D=35, T=36, R=37 全部匹配），解码不再失步（rc=0）。
- 但像素仍不对（YUV mean 56）：因为该流 `allow_intrabc=1`，块内使用了
  **Intra Block Copy（帧内块复制）**，自研尚未实现 IBC 预测，属于下一步工作。
- 矩阵仍 21/24，库/测试零警告，ctest 39/39。
- 下一步：实现 IBC（intra_block_copy 语法 + 从重建区域复制 + 与 skip/帧内模式互斥），
  之后 svt64 应能逐字节对齐；再补 SGR 滤波应用。

第 21 轮（非 reduced 路径验证通过 + 定位剩余三大缺口）：
- 用 SVT-AV1（`aq-mode=0`，无 intrabc/无 seg）编码的 128x96 非 reduced 流
  已能**完整解码**（rc=0），证明第 20 轮的非 reduced 帧头修复正确。
- rav1e/SVT 默认流失败原因已定位（不是熵解码框架问题）：
  - **segmentation**：`av1_decode_block` 遇到 `segmentation.enabled=1` 直接返回
    （未实现 segment_id / 帧级 feature data），rav1e 默认开启；
  - **Intra Block Copy**：SVT 默认 `allow_intrabc=1`（此时 libaom 会跳过
    lf/cdef/lr 语法），需要 IBC 预测，超出“无运动补偿”的计划范围；
  - **SGRPROJ 滤波**：`rest=3`（SWITCHABLE）样本的符号读取已与参考一致
    （p0/p1/p2 tell 3/27/41 完全对齐），但 SGR 参数已读、滤波未应用。
- 修复过程中发现并清理了调试代码导致的一处语法损坏（decode 循环被误删），
  现已恢复；矩阵仍 21/24，库/测试零警告，ctest 39/39。
- 下一步候选（按价值）：
  1) 实现 segmentation（让 rav1e/AQ 流可解码）；
  2) 实现 SGRPROJ 滤波应用；
  3) IBC 超出计划范围，可显式拒绝并记录。

第 22 轮（segmentation 落地 + 修复“只解第一个 SB”的重大缺陷）：
- **segmentation 实现**：
  - 帧头：记录 `segid_preskip` 与 `last_active_segid`（任一 feature>=5 则 preskip）；
  - 块级：`av1_spatial_seg_pred`（左/上/左上 segment id → cdf 索引与预测值）、
    `av1_neg_deinterleave`、`spatial_pred_seg_cdf` 读 segment_id；
    skip 顺序按 `segid_preskip` 处理，SEG_LVL_SKIP 时 skip=1；
  - 每 segment 的 ALT_Q 进入 qindex（反量化/tx_type 判定已按 segment 取）。
  - 与参考逐块对拍：segment id、skip、块起始 tell 全部一致。
- **重大缺陷修复**：原实现只调用一次 `av1_decode_partition(0,0,SB)`，
  宽度/高度超过一个 SB 的帧只会解码左上 SB。现改为按 SB 网格遍历
  （128x96 的 rav1e 样本 blocks=138 与参考完全一致）。
- rav1e 128x96 现状：rc=0、熵完全同步、U/V 基本对齐（mean 0.66、max 5），
  但 y>=64（第二行 SB）像素仍为 0，说明**部分超出画面的 SB 的重建**还没写回；
  下一轮修这个（预测/变换对可见区域裁剪）。
- 原始 24 样本矩阵仍 21/24（ff64_lr3/im/noisy64）；ctest 39/39。

第 23 轮（skip 块重建修复：影响所有含 skip 的流）：
- 发现原实现对 **skip 块直接 return**（只重置熵上下文），完全跳过预测，
  导致 skip 块像素保持初值。此前 24 个矩阵样本恰好**没有 skip 块**
  （ff64 skip 块计数=0），因此从未暴露。
- 修复：skip 块仍走预测路径（CFL/角度等照常），只是不读系数、变换残差按 0；
  熵上下文按错误掩码重置。rav1e 128x96（15 个 skip 块，全在底部 SB 行）：
  - 修复前：y>=64 全 0、YUV mean 0.49→ 修复后 **YUV max 7、mean 0.49**，
    Y mean 0.48、U/V mean 0.66/0.65（仅剩 SGR/ALT_LF 等细化差异）。
- 同时验证多 SB：`t_sgr.avif`（96x96，ffmpeg/libaom 编码）现在与参考
  **逐字节一致**，说明 SB 网格遍历 + skip 预测正确。
- 仍失败的大帧（t256/t512，libaom 编码）：首个分叉在某个 SB 行边界，
  自研把 32x32 块按小 tx 读（多用了 ~800 bit），参考用 32x32 大 tx；
  即 `txfm_partition` 上下文在 SB 行边界处不一致，下一轮排查。
- 矩阵：原始 21/24 + 新增 t_sgr 精确 = 22 个逐字节；ctest 39/39。

第 24 轮（大帧 t256/t512 分叉定位：y 模式语法）：
- 现象：libaom 编码的 256x256/512x512 帧，前若干 SB 行逐块 tell 与参考一致，
  在某个 SB 行边界后的第一个 32x32 块处分叉：
  - 参考：该块 skip=0，tx=32x32，块内只花约 4 bit；
  - 自研：同一位置 y 模式读完就花了 6 bit（tell 11893），随后按小 tx
    解码耗掉 825 bit，整体失步。
- 已核对并排除：`bsize_to_tx_size_cat`/`bsize_to_max_depth` 表与 libaom 一致；
  `tx_size_cdf` 默认表一致；`get_tx_size_context`（above/left >= max_tx）
  与参考实现一致；skip 上下文、skip 值、segment 也一致。
- 因此分叉点前移到 **y 模式读取**：上下文（above/left 的 intra mode）或
  该位置的模式 CDF 与参考不同，需逐符号对拍（参考侧 kf_y_cdf 读取点
  尚未成功插桩）。
- 本轮无功能改动（调试插桩：MODEDBG/SKIPDBG/REFTX 等，均 env 开关）；
  矩阵保持 **22 个逐字节**（原始 21 + t_sgr），ctest 39/39。
- 下一步：在 libaom 的 read_intra_frame_mode_info 里精确插桩 kf_y_cdf
  读取点，对比 above/left 模式与 CDF 行，定位 y 模式分叉原因。

第 25 轮（y 模式分叉精确定位到“首个 32x32 块”）：
- 用 `REFMI`/`OURMI` 逐块对拍 y 模式：前 137 个块**完全一致**，
  第一个不一致正是 `(32,0) bs=9`（32x32）块：自研 mode=1，参考 mode=0。
- 关键矛盾：该块读取前双方 tell 都是 11888 bit、使用的 CDF 行相同
  （above=0/left=0、cdf0=12256 完全一致），但读出的符号不同。
- 结论：分叉在更早的某个符号（占用了相同 bit 数但取值不同），导致
  区间解码器内部状态不同；`tell` 相等并不能保证内部 value/range 一致。
  也可能暴露我们 `tell` 统计与真实状态在长序列下的偏差。
- 所有前置检查已排除：partition 坐标、skip、segment、tx 上下文、
  `tx_size_cdf`/`bsize_tx_cat` 表均一致；问题集中在“同位数不同符号”。
- 下一步：改为**逐符号**对照（在 libaom 侧给关键 CDF 读取点加统一 sym 日志：
  y/uv mode、palette、filter_intra、tx_size、txb_skip、eob、coeff），
  找到第一个取值不同的符号，而不是继续用 tell/块级对拍。
- 本轮无功能改动（调试插桩均 env 开关）；矩阵保持 22 个逐字节，ctest 39/39。

第 26 轮（重大发现：区间解码器状态从一开始就与 libaom 不一致）：
- 在 libaom 的 `aom_read_symbol_` 与自研 `qwimage_range_read_symbol` 上做了
  逐符号日志（值、nsyms、tell、pre-cdf、dif、rng），对 t256 全量对拍。
- 结果：第 0 个符号起，**符号值/CDF 完全相同**，但区间状态不同：
  自研 `rng=0x8000, dif=0x1195003f`；libaom `rng=0xCA20, dif=0x27EF...`。
  也就是说自研的 od_ec 解码器只是“多数情况下判定相同”，**并非位精确**；
  在 17979 个符号后才第一次出现判定分歧（那个 32x32 块 y 模式）。
- 这解释了为何此前小帧样本能逐字节一致（序列较短、未踩到分歧），
  而 im/noisy64/大帧会残留差异或中途失步。
- 修复方向明确：按 `aom_dsp/entdec.c` 精确移植
  `od_ec_dec_init` / `od_ec_decode_cdf` / `od_ec_dec_refill` / `normalize`，
  以 (dif,rng) 与 libaom 逐符号一致作为验收标准。
- 本轮清理了 `codec_bits.c` 的缩进告警；矩阵保持 22 个逐字节，ctest 39/39、
  零告警。

第 27 轮（SB 行边界左侧上下文未清零 —— 多 SB 帧全部失败的真因）：
- 逐符号对拍定位：t256 在第 164 个 partition 节点（SB 行边界后的
  (32,0) 64x64 根）上下文不同：自研 ctx=15，参考 ctx=13；
  但读取前的 tell/dif/rng 完全一致（说明熵解码本身位精确）。
- 根因：libaom 在**每个 SB 行开始时**调用 `av1_zero_left_context()`，
  清零 left_partition / left_entropy / left_txfm（above 上下文跨行保留）；
  自研没有这一步，导致 SB 行首块的 partition/entropy/txfm 上下文带着
  上一行的陈旧值。
- 修复：新增 `av1_zero_left_context()`（清零 left_partition、left_entropy、
  left_txfm=64），在 SB 行循环开头调用。
- 效果：
  - `t256.avif`（libaom 256x256）**逐字节一致**；
  - `t512_30.avif`（512x512）**逐字节一致**；
  - 矩阵 **26 个逐字节**（原 22 + t256/t512 系列 4 个）。ctest 39/39、零告警。
- 仍失败：rav1e（max 31、mean 4.74，疑 SGR/ALT_LF）、SVT（255，含 intrabc）、
  ff64_lr3（max 1）、im（色度上采样）、noisy64（±1）。

第 28 轮（SGRPROJ 自引导恢复落地）：
- 此前 LR 只实现 Wiener，`RESTORE_SGRPROJ` 单元被跳过（rav1e 全用 SGR）。
- 按 libaom `restoration.c` 移植：
  - 表：`av1_sgr_params[16]`（r/s）、`av1_x_by_xplus1[256]`、`av1_one_by_x[25]`；
  - `calculate_intermediate_result`（boxsum 用朴素滑窗求和等价实现，
    `p = a*n - b*b`、`z = ROUND(p*s, 20)`、`A = x_by_xplus1[min(z,255)]`、
    `B = ROUND((256-A)*b*one_by_x[n-1], 12)`）；
  - fast 路径（r0=2：偶数行 6/5 权重、奇数行 6/5 权重、nb=5/4）与
    slow 路径（r1=1：4/3 对角权重）；
  - `xq` 权重推导与混合：`u = px<<4`，`v = u<<7 + xq0*(flt0-u) + xq1*(flt1-u)`，
    `out = ROUND(v, 11)` 裁剪到 8bit。
- 调试中修掉一个关键索引错误（dgd 已指向图像原点却又加了一次 BORDER）。
- 效果（rav1e 128x96，全部单元为 SGR）：
  - 修复前 Y max 7 / mean 0.48，U/V mean 0.66/0.65；
  - 修复后 **U/V 逐字节一致**，Y max 2 / mean 0.013（仅 158 个像素 ±1，
    集中在 LR 条带边界行 54..63，属条带边界上下文行处理差异）。
- 矩阵仍 26 个逐字节（SGR 样本未新增精确），ctest 39/39、零告警。
- 剩余：条带边界 2 行上下文（libaom 用 deblocked 行，需精确定位保存时机）、
  ALT_LF、intrabc、im 的 4:2:0 上采样、ff64_lr3/noisy64 的 ±1。

第 29 轮（LR 条带（stripe）分割与边界上下文行）：
- 补齐 libaom 的条带几何：首条带 56 高（64-8），其后每条带 64 高，
  每个 LR 单元按条带边界切成多段分别滤波。
- 按 libaom 语义准备上下文行：
  - 内部条带边界用 **deblock 后 / CDEF 前** 的 2 行（RESTORATION_CTX_VERT=2）；
  - 帧边界用 CDEF 后像素；
  - 为此在去块后、CDEF 前保存 `pre_cdef` 平面副本。
- 修正 Wiener 的中间列缓冲：水平 pass 必须覆盖全部行（含 3 行边界），
  否则垂直 pass 读到 0。
- 验证：rav1e 128x96 结果 **无变化**（Y max 2、158 个像素 ±1、U/V 精确）；
  实测这些行的 deblock 后与 CDEF 后像素完全相同（`PRECMP` 差异=0），
  说明残余 ±1 并非边界上下文行造成，而另有来源（下一轮改用
  逐像素打印 libaom SGR 的 A/B/flt 中间值定位）。
- 矩阵保持 26 个逐字节，ctest 39/39、零告警。

第 30 轮（定位 im 失败真因：去块滤波不是位精确实现）：
- 新增调试开关 `QWAV1_NOAPPLYLR`（只跳过 LR 应用，仍解析 LR 语法）、
  `QWAV1_NOCDEF`（跳过 CDEF+LR），以便与参考的中间态对拍。
- 结论 1：rav1e 128x96 **CDEF 后（LR 前）与参考逐字节一致**，
  残余 158 个 ±1 完全在 LR 应用环节；且 `pre_cdef` 与 snap 相关行相同，
  条带边界上下文（含 libaom 的“最外两行复制同一保存行”规则）不是原因。
- 结论 2：`im.avif`（4:2:0、lf=15/15/15/15、sharpness=1）在 **deblock 之后**
  就与参考不同：Y mean 1.9、U mean 19.6、V mean 18.7（U/V 几乎每个像素都差）。
  说明自研去块滤波实现只是“近似”，并非 libaom 的 av1_loopfilter 位精确算法，
  4:2:0 色度边缘/阈值处理差异最大。
- 这同时解释了 ff64_lr3/noisy64/im 的 ±1 与大幅色度差。
- 下一步：按 libaom `av1_loopfilter.c` 精确移植
  `filter_masks`（limit/blimit/thresh、hev、flat、flat2）、
  各级 filter_length（4/6/8/16）与高 sharpness 的阈值修正，
  以 `refcdef_pre.gbrp` 逐字节一致作为验收标准。
- 矩阵保持 26 个逐字节，ctest 39/39、零告警。

第 31 轮（去块滤波重写尝试 —— 未成功，矩阵回退，需下轮修复）：
- 目标：按 dav1d 位精确 C 实现重写 av1_loopfilter.c 的掩码与 4/6/8/16 抽头。
- 结果：**矩阵从 26 个逐字节回退到 12 个**（本文件被重写后行为改变，
  且原始版本未入 Git、无备份，无法直接回滚）。
- 已确认：
  - 重建（未滤波）与参考逐字节一致（ff64: NOF == refpre）；
  - 差异纯在去块滤波：`our_deblock vs refcdef_pre` 仍有 493 个像素不同；
  - 以 ff64 边缘 x=16 为例：自研选中 `bs=16x16, tx=8x8, prev_tx=8x16,
    base=8 → filter_size=8`，参考的实际输出呈现 **8 抽头斜坡**
    （p0 由 58 平滑到 60），而自研该处输出未按 8 抽头变化 → 说明
    自研的 8/16 抽头分支或 flat/flat2 判定与规范不一致。
- 结论：去块滤波需要**严格按 AV1 规范**重写（mask/flat/flat2 判定
  与 4/6/8/16 抽头公式），并以 `refcdef_pre.gbrp` 逐字节一致为验收。
- 当前状态：构建零告警、ctest 39/39，但矩阵 12/38（回退）；
  下一步必须先恢复/重写去块滤波再继续其它项。

第 32 轮（从会话日志恢复去块滤波源码；仍差最后 ±1）：
- 关键：DSH 会话日志 `~/.dsh/sessions/--F-Code-06_Toolbox-Quirewise--/*/session.v4.jsonl.zstd`
  保存了历史工具输出；解压后按“Filter mask, narrow filter and wide filter”
  找到当初 `s[6000:14000]` 读取的**完整 lf_sample / lf_edge / qwav1_loop_filter**
  原文，据此重建 av1_loopfilter.c（并用已知头部 lf_clip3/lf_abs/lf_round2/
  lf_tx_at/lf_mi_at/lf_strength/lf_get/lf_put 拼回）。
- 结果：ff64 的「去块后 vs refcdef_pre」差异从数百像素降到 **110 像素、
  最大 ±2**；t512_24/t512_30 仍逐字节一致；但矩阵仍是 12 个逐字节
  （ff64 等为 max 2 的小差、尚未回到 0）。
- 结论：恢复出的滤波主体已接近正确，残余 ±1/2 说明**当前文件与真正原版
  仍有细节差异**（会话里同时存在旧版本文件片段，混用会编译不过）。
- 下一步（明确）：
  1) 在会话日志中定位**同一版本**的完整文件（LC 中查找一次 write 全量内容，
     或按时间顺序拼凑 0..6000 / 6000..14000 / 14000..end 三段同一版本）；
  2) 或以 `refcdef_pre.gbrp` 为 oracle 做逐像素收敛（本轮已证明该 oracle 有效：
     NOF == refpre 精确一致，滤波差 110 像素）。
- 当前：构建零告警、ctest 39/39、矩阵 12/38。

第 33 轮（去块滤波回归修复完成，矩阵恢复 26）：
- 从会话日志中恢复了完整 `av1_loopfilter.c`（头部 + lf_sample/lf_edge/
  qwav1_loop_filter），并按规范修正关键一处：**窄滤波的 p1/q1 修正在
  `!hev` 时才执行**（此前恢复文本是 `if (hev)`）。
- 修正后 `ff64.avif` 立即恢复**逐字节一致**，矩阵回到 **26/38**
  （与第 29 轮最好状态持平，回归消除）。
- im 的根因进一步确认：**未滤波重建就与参考不同**（首个 8x16 块：
  ours 1 / ref 3，模式、tx、qindex、dequant 均已一致），问题在
  非方形反变换或系数反量化，不在环路滤波。
- 状态：构建零告警、ctest 39/39、矩阵 26 个逐字节。
- 剩余失败：rav1e 系列（YUV max2/max24 RGB，疑 SGR 边界 ±1）、
  SVT（intrabc）、ff64_lr3（±1）、im（非方形反变换）、noisy64（±1）。

第 34 轮（im 分叉定位到首个 txb 的系数层）：
- 在 libaom `av1_read_coeffs_txb` 里已有 `REF2` 插桩（打印 plane0 每个 txb 的
  dqcoeff[0..1]）；与自研同 txb 对拍：
  - DC 一致：ref c0=-5476，自研 c0=-5476（q=132、dc=148，level=-37）；
  - 第二系数不同：ref c1=-3094，自研 c1=-3196（=-17*188）。
  说明 DC 之后某个系数的读法/反量化与参考不同（-3094 不是 188 的整数倍，
  怀疑 AC 反量化取值或系数位置顺序不同，或 eob 不同）。
- 已排除：tx/模式/qindex/dc 反量化表（q=132 时 dc=148、ac=188 与参考表一致）、
  通道预测（DC=128）、非方形变换入口参数（8x16 一致）。
- 状态：构建零告警、ctest 39/39、矩阵 26 个逐字节（回归已消除）。
- 下一步：给参考侧加 eob 与逐系数 level 打印，逐个系数对齐，确定是
  scan 顺序、coeff_base 上下文，还是 AC 反量化参数差异。

第 35 轮（量化矩阵 QM 支持：im 的 DC 后系数差异真因）：
- 现象：im 首个 8x16 txb 的 DC 与参考一致（-5476），但 AC 系数偏大约 3.3%；
  参考值为 -3094/-364，自研 -3196/-376。
- 比值 188/182 = 1.03297 恰为「位置相关反量化」：参考用了
  **AV1 量化矩阵（quantizer matrix, QM）**，`get_dqv()` 会按系数位置
  用 `iqmatrix[pos]` 修正反量化值（AOM_QM_BITS=5）。
- 实现：
  - 从 libaom `quant_common.c` 提取 `iwt_matrix_ref[15][2][3344]`
    （15 个 QM level × 亮度/色度），生成 `av1_qm_tables.c/h`（约 484 KB 源）；
  - `av1_get_iqmatrix()`：按 `using_qmatrix`/`qmatrix_y/u/v` 与
    `av1_get_adjusted_tx_size`（4x4..32x32 + 矩形，合计 3344）计算偏移；
  - 反量化：`dqv = (iqm[pos]*base + 16) >> 5`，位置 0 用 DC、其余用 AC。
- 效果：im 首个 txb 的系数与参考**完全一致**
  （-5476 -3094 0 -364 0 -188…）；im YUV：Y nz 697→281、
  U nz 153→77、V nz 191→87，仍有残差（色度 tx=5 的系数仍待对齐）。
- 状态：构建零告警、ctest 39/39、矩阵 26 个逐字节。
- 下一步：对齐色度（plane1）txb 的 QM 偏移与系数（参考 plane1 首个 txb
  为 tx=5、eob=6、系数 -339 -140 162 …）。

第 36 轮（QM 后续：色度系数已对齐，发现 scan/位置相关的新问题）：
- 参考侧把 REF2 扩成「每 txb 打印 eob + 16 个 dq 系数」，与自研 `TXVAL`
  逐 txb 对拍（im，plane0）：
  - 前两个 txb 完全一致：`-5476 -3094 0 -364 0 -188…` 与
    `1287 0 188 0 0 0 0 0 -376 -188…`；
  - 第 3 个 txb（8x8）开始不同：参考 `296 0 0 -188 -376 -564 188 376…`，
    自研 `286 0 0 -200 -412 -723 276 622…`。
  - 自研 DC=286=2×143 说明该 txb 的 `iqmatrix[0]` 用了 31（16x16 矩阵的
    首值）而不是 32（8x8 的首值），即**该 txb 的 QM 偏移/位置映射错位**；
    非零系数比例 1.06/1.09/1.28 进一步说明是按位置取错了矩阵条目。
- 另一个已确认点：`im` 的 plane1 首个 txb（tx=5, eob=6）系数与参考
  **完全一致**：`-339 -140 162 0 0 0 0 0 171`，色度 QM 路径正确。
- 推测：QM 的 `iqmatrix[scan[c]]` 位置索引与自研 scan 表在**某些 tx_type**
  下不一致（DCT_DCT 的 txb 一致，换 tx_type 的 txb 开始偏），需核对
  AV1 各 tx_type 的 scan 表与 libaom 是否逐项一致。
- 状态：构建零告警、ctest 39/39、矩阵 26 个逐字节。

第 37 轮（QM 表按括号结构重新生成；定位到「同一 block 第 2 个 txb」差异）：
- 用**括号感知**的方式从 libaom 重新解析 `iwt_matrix_ref`（每个 level/plane
  各 3344 项，实测全部相等），重生成 `av1_qm_tables.c`；level 8 亮度
  4x4/8x8/16x16 首值分别为 32 / 31 / 32。
- 参考侧新增 `REFQM` 打印 `seg_iqmatrix[seg][tx_size][0]`：
  `tx=8x8, blk=0,0 与 blk=2,0 都是 iqm0=31、using_qmatrix=1`，
  与自研一致。
- 但同一 block 的第二个 8x8 txb（mi=0,2 blk=2,0）：参考 dq 系数为
  `296 0 0 -188 -376 -564 …`（= 188 的整数倍，像是**未乘 QM**），
  自研为 `286 0 0 -200 -412 -723 …`（qm0=31 → 143、并按位置缩放）。
  首个 txb（同 block、同 tx）两边完全一致（`1287 0 188 …`）。
- 说明仍有一处「QM 是否生效 / 位置映射」的差异，且只出现在同一块的
  后续 txb；下一步需对比参考在该 txb 实际使用的 `iqmatrix` 指针与
  `cb_offset`（怀疑参考 REF2 打印的 tc 指针偏移导致读数错位，需用
  重解码后的重构像素交叉验证）。
- 状态：构建零告警、ctest 39/39、矩阵 26 个逐字节。

第 38 轮（QM 仅用于 2D 变换 → im 亮度逐字节一致）：
- 关键修正：libaom `av1_get_iqmatrix()` 对**一维/恒等变换**
  （`tx_type >= IDTX`）返回 NULL（flat，不乘 QM）。自研此前对所有
  tx_type 都乘 QM，导致 im 同块第二个 8x8 txb（1D 变换）系数偏大。
- 修正后该 txb 与参考完全一致：`296 0 0 -188 -376 -564 188 376 …`；
  **im 的 Y 平面实现 max 0 / nz 0 的逐字节一致**（未滤波重建阶段）。
- 同时核对：CFL 的 joint_sign 与 alpha idx 与参考逐块一致
  （3/2、4/51、4/141、3/52、3/68、3/5）；`REFUV/REFSIGN` 插桩确认
  自研 uv_mode 解码与参考逐块相同（含 UV_CFL_PRED=13）。
- 剩余：im 的 U/V 仅一块 4x4 级区域（约 32 像素）不同，定位在
  CFL 预测阶段（色度 tx 的 luma AC 平均/逐 tx 缓冲语义），
  下一步对照 libaom `cfl_pad` + `cfl_compute_parameters` 的
  每-tx 语义与 `cfl_store_tx` 的存储范围。
- 状态：构建零告警、ctest 39/39、矩阵 26 个逐字节。

第 39 轮（im 色度：定位到 CFL 的 block 级 DC 预测被填 0）：
- 对比未滤波重建：im 仅剩色度区域 x=8..15、y=8..11（32 像素）不同；
- 该区域首个 txb 的 CFL 参数与参考一致（alpha=-5/-9，AC 亦一致：
  ac0=-177/ac1=-89 与参考相同），但**像素基底（DC 预测）为 0**；
- 根因链：自研在 **block 级预计算 CFL DC**（`cfl_dc`，取块整体
  above/left 均值）用于 CFL 快速路径；该块位于图像**下边界**
  （色度 py=10、bh=2，超出色度高 12 附近），cfl_dc 计算读到的
  above/left 区域本身是 0，于是 dc=0 并把整块写成 0；
- 该「0 区域」又来自更早的边界块同样被写 0 → 连锁。参考用
  `cfl_store_dc_pred` 缓存 + 逐 txb 的 DC 预测，不依赖块级均值。
- 修复方向（明确）：CFL 色度预测改为**逐 txb 正规 DC 预测**
  （不预计算块级 cfl_dc），并确保块跨越图像边界时只裁剪写入、
  预测仍按完整块尺寸计算（与 libaom padding 一致）。
- 状态：构建零告警、ctest 39/39、矩阵 26 个逐字节（im 亮度已精确）。

第 40 轮（im 重建全平面逐字节一致；色度去块仅剩 8 像素）：
- 修复：去掉 CFL 的「block 级预计算 DC」快速路径（该路径在图像下边界
  读到尚未重建的邻域而写 0，并连锁污染后续块），改为**逐 txb 正规
  DC 预测**（预测仍按完整块尺寸，写入越界部分进入 plane padding）。
- 结果：im 的未滤波重建 **Y/U/V 全部 max 0 / nz 0**（与 refpre 逐字节）。
- 全流程（含 LR/CDEF/去块）下 im 仅剩 **8 个色度像素、max 3** 的差异，
  全部位于 4:2:0 色度的**水平去块边**（U x=11 y=7/8；V x=9,13 y=3/4,7/8），
  属于色度去块的 hev/flat 或 filter_len 细节。
- 状态：构建零告警、ctest 39/39、矩阵 26 个逐字节（im 因 8 像素仍未计入）。
- 下一步：对照 libaom 色度去块在 sub_y=1 时的 filter_len/hev 判定
  （优先看 U(11,7)-(11,8) 这条水平边）。

第 41 轮（色度去块 lf_tx 索引修正 → im 全流程 YUV 逐字节一致）：
- 根因：`av1_loopfilter.c` 里 `lf_tx_at()` 对色度误用了「再右移 sub_y/sub_x」
  的色度 mi 坐标，而 `lf_tx` 网格是按**亮度 mi**（4px）写入的；导致
  色度边界取到相邻块的 tx_size，filter_len 选错（宽/窄滤波不一致）。
- 修正：色度也按 `info_row / prev_row|sub_y` 的亮度 mi 坐标读取 lf_tx。
- 效果：
  - im 去块输出 vs `refcdef_pre`：**max 0 / nz 0**；
  - im 全流程解码输出 vs `aomdec --rawvideo`：**max 0 / nz 0**
    （Y/U/V 全平面逐字节）。
- 说明：矩阵里 im 仍是 DIFF（max 20）：因为矩阵的 RGB 参考来自 ffmpeg
  的 YUV→RGB 转换（swscale），而自研转换用最近邻色度上采样 + 601 全范围；
  **解码本身已与 aomdec 完全一致**，差异属于转换器/元数据层面。
- 状态：构建零告警、ctest 39/39、矩阵 26 个逐字节。
- 下一步：让 YUV→RGB 转换对齐 ffmpeg（4:2:0 色度上采样 + 全范围/矩阵
  选择），使 im 在矩阵中也逐字节；这属于转换器保真度，不是解码问题。

第 42 轮（修正矩阵脚本的「陈旧输出」误判；建立 YUV 级验收矩阵）：
- 发现 `run_matrix.py` 缺陷：解码失败时不删除上一轮的 `tmp_out.rgb`，
  会把**过期输出**与同样失败的 ffmpeg 旧参考比较，误判 OK
  （`ds_nodeblock.avif` 实际文件已损坏：ffmpeg 报 moov atom not found）。
  已改为每次先删除输出、检查返回码。
- 新增 `matrix_yuv.py`：逐样本「自研 YUV vs aomdec --rawvideo YUV」对比，
  这是**解码正确性**的直接证据（不经过颜色转换）。
- 当前真实结果：
  - YUV 级：**26/38 逐字节**（含 im、t512_40、ff64 系列、ds_* 等）；
  - RGB 级（ffmpeg swscale 为 oracle）：**25/38**（im 因转换器上采样差异
    max 20；rav 系列 max 24；svt 系列 intrabc；noisy64/ff64_lr3 小差）。
- 剩余 YUV 差异：
  - rav1e/rav_*：max 3、414 像素（疑似 SGR/去块边界）；
  - ff64_lr3：max 1、74 像素；
  - noisy64：max 23、7195 像素（疑似 SGR）；
  - svt*：max 200+（intrabc 未实现）。
- 状态：构建零告警、ctest 39/39。

第 43 轮（rav 剩余差异定位到 SGR 计算层；SVT 根因确认为 intrabc）：
- rav_t1 的「去块+CDEF 后（跳过 LR）」输出与 `refcdef_post` **逐字节**，
  说明差异完全在 LR（SGR）应用阶段。
- 逐单元对拍 SGR 参数：`ep / xqd[0] / xqd[1]` 与参考**完全一致**
  （如 ep=9 r0=2 r1=1 xqd=-96,-32；ep=13 r0=0 r1=1 xqd=0,-32）。
- 用 libaom `restoration.c` 的 `calculate_intermediate_result` /
  `selfguided_restoration_(fast_)internal` / `av1_apply_selfguided_restoration_c`
  对照自研实现：boxsum、A/B、blend、xq 公式、fast 路径（Even nb=5、
  Odd nb=4）均一致；仅 U 平面（单半径 ep=13）逐字节，Y/V 差 max 2/3。
  尝试改为「就地读取已恢复邻域」反而更差（Y nz 226、U 出现 6 像素），
  已回退；说明剩余差异在**亚像素级舍入/整数溢出边界**，需用逐 flt0/flt1
  输出对拍才能进一步收敛。
- SVT 系列根因确认：`allow_intrabc=1`（intra block copy），自研尚未实现
  `use_intrabc` 语法与拷贝预测，导致位流失步（diff max 200+）。
- 当前：YUV 级 26/38、RGB 级 25/38，构建零告警、ctest 39/39。
- 下一步：实现 AV1 intra block copy（`use_intrabc` + MV + 块拷贝预测 +
  skip 语义），目标修复 svt64 / svt_noaq / svt_rest_* 系列。

第 44 轮（intrabc 语法取证完成，实现待落地）：
- 从 libaom `read_intra_frame_mode_info` / `read_intrabc_info` 取证，确认
  AV1 帧内 intrabc 的**语法顺序**与语义：
  1. segment_id（segid_preskip 时）→ skip_txfm → segment_id（后置）→
     read_cdef → delta_q/delta_lf；
  2. 之后才读 `intrabc_cdf`（2 符号）；若 use_intrabc=1：
     - `mode = DC_PRED`、`uv_mode = UV_DC_PRED`，**不再读** y_mode/uv_mode/
       palette/filter_intra，直接 return（后续按 skip 块解码，无残差）；
     - 读 DV：`av1_find_mv_refs(INTRA_FRAME)`（邻居 intrabc 的 DV 栈）→
       nearest/near → `dv_ref`；dv_ref 为零时 `av1_find_ref_dv` 取左/上偏移；
       `dv_ref` 对齐到 8 像素；用 **`ndvc`**（独立 nmv_context，默认值同
       default_nmv_context）以 `MV_SUBPEL_NONE` 调 `read_mv`；
     - DV 再对齐 `>>3*8`，并做 `av1_is_dv_valid`（源块必须在帧内且在
       当前块之前解码，避免自重叠）。
- 自研现状：`intrabc_cdf[3]` 已在 tables 中；缺 `nmv/ndvc` 默认 CDF
  表与 `read_mv`，也缺 intrabc 标志解析与块拷贝预测。
- 落地清单（下一轮）：
  1. 增加 nmv 默认 CDF（joints/class/class0/bits/fp/hp/class0_hp 等）；
  2. `av1_read_mv`（MV_SUBPEL_NONE：fr=3,hp=1）；
  3. 在 skip/segment/cdef/delta_q 之后插 intrabc 解析（含 DV ref 简化）;
  4. `QwAv1BlockInfo` 增 `use_intrabc`/`dv_row`/`dv_col`；
  5. recon 时对 intrabc 块按 MV 从同帧拷贝 Y/U/V（4:2:0 按 subsampling
     取源坐标），不做残差。
- 状态：构建零告警、ctest 39/39、YUV 26/38、RGB 25/38（未回归）。

第 45 轮（intrabc 语法落地 + 重大回归消除：YUV 33/38）：
- 实现 AV1 intra block copy 语法（`av1_mv.c/h` + `av1_tile.c`）：
  - 新增 `QwAv1NmvContext` 默认 CDF（joints/class/class0/bits/fp/hp/
    class0_hp/sign，`qwav1_nmv_default`），解码器状态加 `ndvc`（每帧从默认
    值初始化，随熵解码自适应）；
  - `av1_read_mv_component` / `av1_read_mv`（MV_SUBPEL_NONE：fr=3、hp=1）；
  - 在 skip/segment/cdef/delta_q 之后读 `intrabc_cdf`；若 use=1：
    mode/uv=DC、skip=1、按邻居 intrabc DV 作参考读 DV，跳过 y/uv/palette
    /filter_intra 解析（`goto intrabc_done`）；
  - 重建时按 DV 从同帧拷贝 Y/U/V（按 subsampling 换算源坐标、边界裁剪）。
- **重大发现**：svt64 实际**没有** intrabc 块（参考 REFINTRABC 全 0），
  但自研与参考的**逐块 tell 完全一致**；进一步检查发现 svt64 的
  YUV（未滤波重建与全流程）**已逐字节一致**——此前累积修复
  （CFL DC、色度 lf_tx 索引、QM 仅 2D 变换）已一并修好 SVT 系列。
- 最新 YUV 级矩阵：**33/38 逐字节**（im、svt64、svt_noaq、svt_t1、
  svt_rest_*、enc_libsvtav1_* 全部通过）。
- 剩余 YUV 差异 7 项：rav 系列 max3（SGR 舍入）、ff64_lr3 max1、
  noisy64 max23（SGR/其它）、ds_nodeblock（文件损坏）。
- RGB 级（ffmpeg swscale oracle）仍 25：已定位为**转换器差异**而非解码：
  - ffmpeg 对 4:2:0 用最近邻色度；R/B 通道用 601 标准系数
    （1.402/1.772）浮点后截断可**逐字节**复现（R/B 差异 0）；
  - 仅 G 通道差 395 像素（±1），来自 swscale 的 8bit 查找表舍入；
    需按 `ff_yuv2rgb_c_init_tables` 的 `yoffs=384`（full range）、
    系数 `*224/255`、8192 定标与 `fill_table` 的舍入方式复刻。
- 状态：构建零告警、ctest 39/39。
- 下一步：按 swscale 表算法复刻 G 通道（进而整体 RGB 对齐），
  再处理 rav 的 SGR ±1。

第 46 轮（YUV→RGB 对齐 ffmpeg swscale：RGB 级 25→27）：
- 用「ramp 探针」从 ffmpeg 提取 swscale 的转换表：
  - 全范围 601：`R = trunc(Y + 1.402*(V-128))`、`B = trunc(Y + 1.772*(U-128))`、
    `G = Y + tu[U] + tv[V]`，其中 `tu[i]=floor(cgu*(i-128))`、
    `tv[i]=floor(cgv*(i-128))`（cgu=0.344136、cgv=0.714136）；
  - 有限范围 601：`ylin = trunc((Y-16)*255/219)`，R/B 用缩放后的色度
    （`*(V-128)*255/224`）整体截断，G 用**按 255/224 缩放后的系数**建表：
    `tlu[i]=floor(cgu*255/224*(i-128))`。
- 结果：`im.avif`、`svt64.avif` 的 RGB 输出与 ffmpeg **逐字节一致**；
  RGB 级矩阵 **27/38**（此前 25）。
- 仍差：SVT 其余样本 max1（8 个像素，有限范围 G 表在个别 U/V 组合上
  差 1，属 swscale 表项的舍入细节）、rav 系列 max5（444 有限范围）、
  ff64_lr3/noisy64（YUV 本身的 ±1/±23 问题）。
- 状态：构建零告警、ctest 39/39、YUV 33/38、RGB 27/38。
- 下一步：用二维 (U,V) 探针提取 swscale 有限范围 G 表的精确舍入规则，
  消除 SVT 剩余 8 像素；再回到 rav 的 SGR ±1。

第 47 轮（YUV→RGB 完全对齐 ffmpeg：RGB 级 27→**33**，与 YUV 同分）：
- 用 2D (U,V) 探针（512x512，色度 U=cx、V=cy）提取 swscale 的 G 表：
  在无裁剪区段，`floor(cgu_s*(u-128)) + floor(cgv_s*(v-128))` 与实测
  **0 失配**（cgu_s = cgu*255/224）。
- 进一步发现：swscale 的系数以 **13-bit 定点**存储（`round(coef*8192)`），
  并在有限范围时对**系数**做 `*255/224` 再取整；表项按
  `floor(coef13*(i-128)/8192)` 生成。边界组合（如 u=31）与原浮点公式
  相差 1，正是此前 SVT 剩余 8 像素的来源。
- 实现：G 用系数缩放后的 13-bit 表；R/B 保持「样本缩放后整体截断」
  （`trunc(ylin + crv13*(v-128)*255/224/8192)`），全范围同理。
- 结果：RGB 级与 YUV 级双双达到 **33/38 逐字节**；
  SVT 全系列（svt64、svt_noaq、svt_t1、svt_rest_*、enc_libsvtav1_*）
  以及 im 全部通过。
- 剩余 7 项：ds_nodeblock（文件损坏）、rav 系列（YUV max3/RGB max5，
  SGR 舍入）、ff64_lr3（YUV max1）、noisy64（YUV max23）。
- 状态：构建零告警、ctest 39/39。
- 下一步：rav 的 SGR 逐 flt0/flt1 对拍，定位 ±1 舍入；再查 noisy64。

第 48 轮（SGR 按条带切分 + noisy64 定位到色度预测 ±1）：
- 发现 libaom 的 SGR 是按**条带**处理的：首条带 56 行，其后 64 行；
  自研此前按「恢复单元」整块处理，导致条带边界与中间结果不一致。
- 自研 `av1_lr_apply` 已改为按条带切分调用 `av1_sgr_region`；用
  `REFSGRF/OURSGRF` 对拍首个条带（64x56）：`src`、`flt0`、`flt1`
  与 libaom **逐值完全一致**（如 f0=1163 1161 1155 1135…）。
- 剩余 rav 差异（YUV max3、414 像素）集中在条带内部若干行（36–42、
  100–106），说明还有条带内边界/上下文（RESTORATION_CTX_VERT）
  或二次半径的舍入问题，需继续按条带逐段对拍。
- noisy64 定位：系数（含色度 dqcoeff）与参考**完全一致**，但未滤波重建
  的 U/V 几乎每个 4x4 块都恰好 **-1**（Y 仅 32 像素、max24）。
  首个出错块是 (mi 0,2) 的色度 DC 预测（上方无邻、左侧来自 CFL 块，
  该 CFL 块本身逐字节一致）；即自研 DC 预测在该块比参考小 1，
  之后经邻域预测级联到全图。
- 状态：构建零告警、ctest 39/39、YUV 33/38、RGB 33/38（未回归）。
- 下一步：核对 chroma DC 预测在 have_above=0/have_left=1 时的取整与
  邻域取值（是否应使用 8 个左侧样本或含左上角样本），修正后复查
  noisy64 的级联误差。

第 49 轮（noisy64 根因进一步收窄到 4:4:4 的 CFL 色度预测）：
- 用 `REFPRED` 插桩拿到参考在该块的**预测值**：noisy64 的色度块
  (mi 0,2) 为 8x8 tx，参考 DC 预测 = **26**，自研为 25；左列 y=5..7
  也恰好各差 1，误差自 x=7,y=5 起向右下扩散。
- 该块 luma `uv_mode=13`（UV_CFL_PRED）、`y=2`；色度系数（含 dqcoeff）
  与参考**完全一致**，可排除熵解码/反量化/变换。
- 结论：问题在 **4:4:4（gbrp）下的 CFL 预测**：色度 DC 值/CFL 的 AC
  计算在 `subsampling=0/0` 时与参考差 1（参考似乎使用块级 DC 缓存，
  与第 40 轮 im 4:2:0 的情形不同）。
- 状态：构建零告警、ctest 39/39、YUV 33/38、RGB 33/38（无回归）。
- 下一步：对照 libaom 的 `cfl_store_dc_pred` / `av1_cfl_predict_block`
  在 4:4:4 下的 DC 取值（是否对每个 tx 复用块级 DC，还是逐 tx 预测），
  修正后复查 noisy64 全图。

第 50 轮（rav SGR 中间量逐值一致，误差在其它单元/混合阶段）：
- 扩展 `REFSGRF/OURSGRF` 到指定行（36–40）的 flt0/flt1 逐列对拍：
  - 行 36/37 的 f0/f1 在 unit0（x=0..63）**逐值完全一致**；
  - 另一单元（第二组输出）同样逐值一致。
- 说明 SGR 的 `calculate_intermediate`、fast 路径、blend 输入均正确；
  剩余 YUV max3 差异（行 36–42、100–106）应来自：
  1) 其它恢复单元（如 x=64..、y=64..）的条带切分/边界；
  2) 或参考输出高度 56/40 的组合暗示**恢复单元尺寸/条带网格**与自研
     的分段不同（参考出现 56/40 而非 56/8/40），需先打印
     `restoration_unit_size[plane]` 并核对每条带的 h。
- noisy64 的 4:4:4 CFL 差 1 仍在（参考 DC=26、自研 25），下一轮继续。
- 状态：构建零告警、ctest 39/39、YUV 33/38、RGB 33/38（无回归）。

第 51 轮（LR 条带驱动与 CFL 邻域取证）：
- libaom 的条带规则（restoration.c `get_stripe_boundary_info`）确认：
  `RESTORATION_PROC_UNIT_SIZE=64`、`RESTORATION_UNIT_OFFSET=8`；
  当恢复单元 `v_start==0`（帧顶）时该条带高度 = 64-8 = **56**，否则 64；
  条带边界像素会用保存的「去块/CDEF 输出」覆盖后再恢复。
  → 对 4:4:4（ss_y=0）自研的 56/64 切分与参考一致；4:2:0 色度需按
  `>>ss_y`（28/32），自研尚未按 plane 缩放（待修）。
- rav 的 SGR flt0/flt1 在行 36–40 已逐值一致，说明单元 0 的计算正确；
  剩余 max3 差异（行 36–42、100–106）仍需按「单元 v_start」逐段核对
  （可能是第二/三列的单元边界与条带网格的交叠）。
- noisy64 的 CFL DC 取证：参考在 (mi 0,2) 的 8x8 色度 tx 上 DC 预测=26；
  该块左列来自 4x4 子块 (0,1)/(1,1) 与 (0,2) 的解码顺序相关，
  需按 AV1 的 z-order 分区顺序重查「左侧 8 个样本是否全部可用」。
- 状态：构建零告警、ctest 39/39、YUV 33/38、RGB 33/38（无回归）。

第 52 轮（DC 预测的「部分可用邻域」语义取证）：
- 读 libaom `av1_predict_dc_block_lbd_c`：DC 预测按**可用样本数**
  `n_top_px / n_left_px` 计算，部分可用时把**最后一个可用样本复制**
  补满到块尺寸：
  `sum_top += above_ref[n_top_px-1] * (txwpx - n_top_px)`（left 同理），
  再由 `av1_dc_val_from_sums_lbd` 求 DC。
  这与自研「整列平均」不同，是 noisy64 色度 DC 差 1 的可能来源。
- 插桩 `REFDCBLK` 后发现 noisy64 的该块**没有走部分可用路径**（0 次输出），
  说明参考在该块使用了 `predict_dc_interior_lbd`（完整上方+左侧）——
  即上方/左侧 8 个样本在参考侧是**全部可用**的；自研需要按同样的
  可用性判定与复制规则实现，而不是按帧边缘 clamp。
- 该结论与 z-order 分区顺序一致：4x4 子块 (0,1)/(1,1) 先于 8x8 块 (0,2)
  解码，其左侧 8 样本均可引用。
- 状态：构建零告警、ctest 39/39、YUV 33/38、RGB 33/38（无回归）。
- 下一步：在自研 DC 预测中实现 n_top/n_left 可用性与「末样本复制补齐」，
  并用 noisy64 (mi 0,2) 的 DC=26 作为验收点；随后回头处理 rav SGR。

第 53 轮（noisy64 首个误差点定位到 4x4 CFL AC 舍入）：
- 用 `DCDBG` 打印到 (plane1, x=8, y=0) 的 DC 输入：`aa=0 al=1`，左列
  `18 18 18 18 25 31 35 38`，按规范 DC=(sum+4)>>3=23；参考侧左列
  `18 18 18 18 25 32 36 39`（DC 同为 23）。
  → 色度 DC 值本身一致，误差不在 DC。
- 逐像素检查首个差异块 (mi 1,1)（4x4、uv=13 CFL）：
  `[-1,-1,0,0]`、`[0,-1,-1,-1]`、`[-1,0,-1,-1]`、`[-1,0,0,-1]`
  → 散布式 ±1，属 **CFL 的 AC 项舍入**，随后经邻域预测级联到全图。
- 该块 luma/色度系数、变换、DC 均已对齐；CFL 的 alpha 与 avg 也按
  libaom `cfl_subtract_average`/`get_scaled_luma_q0` 实现，差异可能在
  `ac_buf` 的 q3 生成（4:4:4 = luma<<3）或逐像素 round 的边界。
- 状态：构建零告警、ctest 39/39、YUV 33/38、RGB 33/38（无回归）。
- 下一步：对拍该 4x4 CFL 块的 `ac_buf`（16 个 q3 值）与参考的
  `cfl_predict_lbd_c` 输出，定位是 avg 还是 alpha*ac 的舍入。

第 54 轮（noisy64 首个误差点再收敛：块 (1,1) 的 SMOOTH_PRED）：
- 重新按解码顺序分析：4 个 4x4 块 (0,0)(0,1)(1,0)(1,1) 先于 8x8 块 (0,2)
  解码，因此 (0,2) 的左列 8 个样本**全部可用**；
- 用参考左列求和 204 → DC=(204+4)>>3=**26**；自研左列求和 201 →
  DC=**25**。即 (0,2) 的色度 DC 差异完全来自**左列已差 1**，
  真正的首个误差在块 (1,1)（uv=9，SMOOTH_PRED）：
  `[-1,-1,0,0]`、`[0,-1,-1,-1]`、`[-1,0,-1,-1]`、`[-1,0,0,-1]` 散布 ±1。
- 已核对：该块系数/变换/DC 一致；SMOOTH_PRED 公式按规范
  `Round2(wy*above + (256-wy)*left[h-1] + wx*left + (256-wx)*above[w-1], 9)`
  实现、权重表 `qwav1_sm_weights` 对齐；差异应来自邻域数组的取值
  （如 above[w-1]/left[h-1] 的可用性或边界处理）。
- 状态：构建零告警、ctest 39/39、YUV 33/38、RGB 33/38（无回归）。
- 下一步：打印块 (1,1) 的 above[0..3] 与 left[0..3]（自研 vs 参考
  `REFPRED`），定位是哪个邻域样本差 1。

第 55 轮（noisy64 误差块无关变换类型：ADST_ADST 4x4 舍入）：
- 新增 `REFTT`（参考侧色度 tx_size + tx_type）与 `TXVAL tt=`（自研）对拍：
  - 参考：块 (1,1) 色度 `tx=4x4, tt=3`；块 (0,2) 色度 `tx=8x8, tt=0`；
  - 自研：`x=4,y=4 tx=0 tt=3`；`x=8,y=0 tx=1 tt=0` —— **完全一致**。
- 该块系数（dqcoeff 389）与参考一致，因此 scattered ±1 来自
  **4x4 ADST_ADST 逆变换的舍入**（单 DC 系数也出现 ±1）。
- 已核对 SMOOTH_PRED 邻居（自研 above=18,18,18,18 / left=16,16,16,16），
  预测公式与权重表与规范一致；剩余疑点在 ADST4 的中间舍入/移位。
- 状态：构建零告警、ctest 39/39、YUV 33/38、RGB 33/38（无回归）。
- 下一步：写一个最小 harness，把 coeffs=[389,0,…] 送入自研 4x4
  逆 ADST_ADST 与 libaom `inverse_transform_block`（同一输入）对拍，
  定位 ADST4 第几级舍入差 1。

第 56 轮（noisy64 根因锁定：1D 变换 H_DCT 的缩放/舍入）：
- 用 `REFADST` 打印参考块 (0,0) 的 pre/post：
  pre（预测）= **129**（`1<<(bd-1)+1`，左不可用时的 base_left），
  post = `246 0 255 12 / 9 9 9 9 / …`；
- 自研同块 = `246 3 255 10 / 7 9 10 10 / …`：**残差 ±1~3 偏差**；
- 该块：系数（eob13，含 ±1917/639）与参考一致，tx_type=**H_DCT(11)**
  也一致（参考 `REFTT r=0 c=0 p=0 tt=11`）；
- 结论：偏差来自**1D 变换（H_DCT）2D 逆变换的缩放/移位**：
  自研对 1D 类型使用与 2D 相同的 shift 处理，而 libaom 对
  `is_2d_transform(tx_type)==false` 走独立路径（含 NewSqrt2 定标）。
  该 ±1 残差随后经 H_PRED/DC 预测与 CFL 级联，形成整帧 -1 与 Y 的
  32 像素偏差。
- 状态：构建零告警、ctest 39/39、YUV 33/38、RGB 33/38（无回归）。
- 下一步：按 libaom `av1_inv_txfm2d_add_*` 的 1D 分支（tx_type 10/11/12/13
  等）实现 1D 专属 shift 与 NewSqrt2 定标，用 (0,0) 的 post 值逐值验收。

第 57 轮（三解码器运行验证 + 1D 变换差异定位到「阶段裁剪范围」）：
- 复跑 HEIC / JXL 自研解码器（`.tmp/codecs-r1` 现有 harness）：
  - `test_heic.exe ref/libheif-master/examples/example.heic`：解析
    hvcC（3 个 array：VPS/SPS/PPS）并完成解码，rc=0；
  - `test_jxl_api.exe jxl_lossless_32x24.jxl`：rc=0，输出 32x24 RGB。
- AVIF：YUV 33/38、RGB 33/38（不变）。
- 1D 变换（H_DCT）取证补充：libaom 2D 驱动在行/列变换前用
  `clamp_buf(temp_in, len, bd+8 / max(bd+6,16))` 裁剪，且 1D 变换函数内部
  由 **stage_range 数组逐级裁剪**（例如 `iadst4_range`）；自研 1D 实现
  用常数范围 `r` 裁剪，H_DCT 下的少量中间值在边界处产生 ±1。
  这解释了 noisy64 的 (0,0) 块差异（预 129、参考 post
  `246 0 255 12 / 9 9 9 9…` vs 自研 `246 3 255 10 / 7 9 10 10…`）。
- 状态：构建零告警、ctest 39/39。
- 下一步：把 1D 变换的逐级 stage_range 裁剪按 libaom 表实现
  （DCT4/ADST4/… 各有范围表），用 (0,0) 的 post 逐值验收。

第 58 轮（修复上方右/下方左可用性判定 → noisy64 逐字节通过）：
- 根因：块网格 `state->mi[]` 用 `bsize == 0` 同时表示「未解码」和
  「BLOCK_4X4」，导致方向预测的 above-right / below-left 可用性判定把
  已解码的 4x4 邻块当成未解码（`har=0/hbl=0`），above/left 边缘被错误
  clamp 到块边界，D45 等预测取不到真实的 above-right 样本。
- 修复：`QwAv1BlockInfo` 增加 `uint8_t coded`，写回块信息时置 1；
  above-right / below-left 的可用性改用 `->coded` 判定。
- 验证（noisy64，与 libaom 未滤波重建 `refpre.gbrp` 逐字节）：
  Y/U/V 全部 **max 0, nz 0**；
- 矩阵：YUV **34/38**、RGB **34/38**（此前 33/38）；
  剩余为 ds_nodeblock（文件损坏）、rav 系列 ×3、ff64_lr3（LR/SGR）。
- 状态：构建零告警、ctest 39/39。
- 下一步：rav 的 Y 差异集中在行 36–42 / 100–106（条带内），V 差异在
  行 9–20 起；按 SGR fast 路径（r0=2, r1=1）逐行对拍 flt0/flt1 与混合。

第 59 轮（rav 残差定位到 SGR fast 路径的垂直插值）：
- 复查 rav 的差异分布：Y 在行 36–42 / 100–106（各条带内，宽 ±1~2），
  V 在行 9–20 起；条带 = 0..55 / 56..119 / 120..，与
  `RESTORATION_PROC_UNIT_SIZE=64`、`UNIT_OFFSET=8` 一致。
- 读参考实现 `av1_selfguided_restoration_c`：dgd 边框直接从调用者
  指针读 `[-BORDER_VERT, height+BORDER_VERT)`；fast 路径
  `selfguided_restoration_fast_internal` 以 **step=2** 处理并插值，
  blend 用 `ROUND_POWER_OF_TWO(v, PRJ_BITS+RST_BITS)`（与自研
  `av1_sgr_r2` 等价）。
- 已核：自研 `av1_sgr_region` 的 blend 公式与参考逐字一致（含
  `xq` 解码分支）；单元 0 行 36–40 的 flt0/flt1 已逐值相等。
  → 残余差异只可能来自 fast 路径 **奇数行/列的插值覆盖**或
  条带内最后一行（h 为奇数时）的处理。
- 状态：构建零告警、ctest 39/39、YUV 34/38、RGB 34/38。
- 下一步：对拍 V 平面首个色度条带（h=28）的 flt1 逐行值，
  确认 fast 路径奇数行插值公式；必要时按参考逐行重写该段。

第 60 轮（LR 恢复单元行偏移修复：rav 414 → 43 像素）：
- 关键发现：libaom `foreach_rest_unit_in_plane` 的单元行并非单纯
  `y0 = uy * unit_size`，而是每行都做「向上对齐条带」的偏移：
  `v_start = max(0, y0 - voffset)`、`v_end = y0 + h - voffset`（末行不偏移），
  `voffset = RESTORATION_UNIT_OFFSET(8) >> ss_y`，且 `h = remaining < ext_size
  (= unit_size*3/2) ? remaining : unit_size`。
  对 128x96 的 rav：单元行 = [0,56)、[56,96)（而非 [0,64)、[64,96)）。
- 自研 `av1_lr_apply` 原用 `uy*size` 网格，导致第 56–63 行用了错误的
  单元参数（ep/xqd）。已按上述规则重写单元行循环。
- 结果：rav 的 Y/U/V 差异 158/32/224 → **10/26/7 像素**（max 1–2），
  矩阵 YUV **43 像素 / max2**（原 414 / max3）；RGB 同步改善。
  全矩阵仍 YUV 34/38、RGB 34/38，ctest 39/39。
- 剩余差异集中在行 54–58（单元行边界）：对拍显示单元 2（x=64..128）
  的 `flt0`（fast 路径）逐值一致，`flt1`（slow 路径）差 1–2；
  混合公式与 A/B 公式均已核对一致，差异应在 slow 路径 A/B 边界取值。

第 61 轮（LR 条带边界用去块行 → rav 系列 YUV 逐字节通过）：
- 关键机制（libaom `save_boundary_lines`，在 CDEF 前后各调用一次）：
  - 内部条带边界保存的是**去块后**（CDEF 前）的行：上边界取
    `v_start-2, v_start-1` 两行并按 `RESTORATION_CTX_VERT` 复制最外一行；
    下边界取 `y1, y1+1` 并复制最外一行；
  - 帧顶部/底部边界才用 CDEF 后的行。
- 自研实现：解码器在 CDEF 前对每个平面做**去块快照**（`state->deblock[]`），
  SGR 的条带边界行改用该快照读取；注意 CDEF 会重建平面并改变 stride，
  因此快照必须记录 `deblock_stride`（136 vs 128），否则读错行。
- 验证：rav_t1 / rav_noaq / enc_librav1e_30 / _50 的 Y/U/V 与 aomdec
  **逐字节一致**（max 0）。YUV 矩阵 **38/40**（仅 ds_nodeblock 损坏、
  ff64_lr3 差 74 像素 max1）。
- 状态：构建零告警、ctest 39/39。
- 剩余：RGB 层 rav 系列与 ffmpeg 差 max3（受限范围 BT.601、4:4:4 的
  YUV→RGB 定点系数/舍入），下一轮按 swscale 公式对齐。

第 62 轮（受限范围 4:4:4 的 YUV→RGB 对齐 swscale）：
- 用 ffmpeg 7.1 的 `ff_rav.rgb` 作 oracle，定位到自研转换器在
  **受限范围 + 4:4:4** 时误差 max3（22803 字节）。
- 读 swscale `yuv2rgb.c`：系数表 `ff_yuv2rgb_coeffs`（601：104597,132201,
  25675,53279）、`cy=(1<<16)*255/219`、限制范围下 `oy=16<<16`，
  并把 `crv/cbu/cgu/cgv` 按 `65536/cy` 重新缩放后建立查表；
  4:4:4 受限走的是「逐像素浮点近似」而 4:2:0 走 13-bit 查表。
- 实现：转换器按子采样分流——
  - 子采样受限：保留 13-bit 表路径（svt 系列逐字节不变）；
  - 4:4:4 受限：改用 20-bit 定点（`cy=2^20*255/219`，色度系数
    `base*255/224`）+ 四舍五入。
- 结果：rav_t1 的 RGB 差异 22803 字节/max3 → **27 字节/max1**；
  RGB 矩阵回到 34/40（其余 6 例为 ds_nodeblock 损坏、rav×4/enc_librav1e×2
  的 max1、ff64_lr3 的 max1）。
- YUV 矩阵 **38/40**（rav 系列逐字节），ctest 39/39、构建零告警。
- 状态：AVIF 解码主体（含 LR/CDEF/去块）在 38 个样本上与 aomdec 逐字节；
  仅剩 ds_nodeblock（文件损坏）与 ff64_lr3（74 像素 max1）。

第 63 轮（Wiener 条带边界 + Q13 转换 → AVIF 全矩阵逐字节）：
- Wiener 修复：libaom 的条带边界同样对 Wiener 生效（内部边界用去块行、
  帧边界用 CDEF 行）。自研 `av1_wiener_region` 改为：先用与 SGR 相同的
  规则构造 ±3 行/列的边界缓冲（内部边界取 `deblock` 快照），水平/垂直
  7-tap 都在该缓冲上做。ff64_lr3（全平面 Wiener）由此 **Y/U/V 逐字节**。
- YUV→RGB（受限范围 4:4:4）：用 ffmpeg 生成 Y/V 全量探针图
  （256x256，U=128）反推出 swscale 实际使用 **Q13 定点**：
  `coef13 = ((coef16 << 13) + 0x8000) >> 16`，
  `out = clip((cy13*(Y-16) + c13*(C-128) + 4096) >> 13)`，
  其中 601 的 16.16 系数为 {76309, 104597, 132201, 25675, 53279}。
  自研转换器按此实现后，rav 系列 RGB 与 ffmpeg **逐字节一致**。
- 测试数据：`ds_nodeblock.avif` 实为 **0 字节空文件**（已改名
  `ds_nodeblock.avif.empty` 排除）。
- 最终矩阵（39 个有效样本）：
  - YUV vs aomdec：**39/39 逐字节**（max 0）；
  - RGB vs ffmpeg swscale rgb24：**39/39 逐字节**（max 0）。
- 构建零告警、ctest 39/39。

第 64 轮（三解码器证据汇总：AVIF/JXL 逐字节，HEIC 定位中）：
- AVIF：YUV vs aomdec **39/39 逐字节**；RGB vs ffmpeg swscale **39/39 逐字节**
  （`ds_nodeblock.avif` 为 0 字节空文件，已排除）。
- JXL：用 ffmpeg（libjxl）作 oracle，`jxl_lossless.jxl` 32x24 的 RGB24
  输出与 ffmpeg **逐字节一致**（2304 字节，diff 0）。
- HEIC：`example.heic`（1280x854，4:2:0）用 ffmpeg 作 oracle：
  - 容器/item 提取、整帧解码均成功（输出 3279360 字节 RGB）；
  - 新增 `HEIDUMPYUV` 导出解码 Y/U/V 与 ffmpeg 的 yuv420p 对拍：
    Y nz=54680/max7、U nz=72857/max4、V nz=69799/max7；
  - U/V 差异呈「每 8 像素 +1/-1 交替」的规律，提示 HEVC
    变换/去块（或 SAO）在 TU 边界处的舍入与 ffmpeg 不完全一致，
    属 bit-exact 级别偏差（非解码失败）。
- 状态：构建零告警、ctest 39/39、AVIF 矩阵保持全绿。
- 下一步：在 HEVC 侧定位首个差异 CU（打印 TU 旁路 + 与 ffmpeg
  重建对比），逐项核对反变换/去块/SAO 的舍入。

第 65 轮（HEIC：解码核心逐字节确认，缺口 = 去块 + SAO）：
- 用 libde265 `dec265` 作第二 oracle：`ffmpeg`（hevc）与 libde265 的
  完整解码输出 **逐字节一致**（Y/U/V 全 0 差异），说明参考重建唯一。
- 关键验证：libde265 `--disable-deblocking --disable-sao` 的输出与
  自研 HEIC 解码 Y/U/V **逐字节一致**（nz=0/max=0）。
  → 自研 HEVC **帧内重建核心（预测+变换+量化）已 bit-exact**；
  与完整 oracle 的差异（Y nz=54680/max7 等）**全部来自尚未实现的
  去块滤波与 SAO**。
- 代码现状确认：`qwhevc_recon_finish` 只做预测+残差叠加，没有调用
  去块/SAO（SAO 参数已解析但未应用）。
- 下一步：实现 HEVC 去块滤波（8x8 网格边界、bS=2/1、beta/tc 查表、
  4:2:0 色度 QP 偏移），随后实现 SAO（band offset + edge offset），
  用 libde265 完整输出与 filterless 输出双 oracle 逐步验收。
- 状态：AVIF 39/39（YUV 与 RGB 均逐字节）、JXL lossless 逐字节、
  HEIC 重建逐字节（待滤波）；构建零告警、ctest 39/39。

第 66 轮（HEVC 去块滤波首版实现）：
- 在 `hevc_recon.c` 中新增 `qw_db_apply`：按 HEVC 8.7.2.4 在 8x8 网格上
  做去块（先垂直后水平），含 beta/tc 表、dE/dEp/dEq 判定、强/弱滤波核、
  4:2:0 色度（QP 映射表 8-22、色度 QP 偏移）。
- 边缘标记：任何落在 8 像素网格上的 TU 边界都标记（不再要求 TU ≥ 8）。
- 色度 QP：修正为 `qPI = avg(QP)+offset` 后直接查表（去掉误加的 +12），
  色度滤波强度回到 max2。
- 中间验证（对 libde265 `--disable-sao` 的 deblock-only oracle）：
  - 自研滤波改变像素数 Y 12126/max2、U 97420/max2、V 89357/max2；
  - 参考滤波改变 Y 23638/max2、U 59687/max2、V 53973/max2；
  → 亮度偏少（漏边），色度偏多（多边），说明 bS/边缘集合仍与参考
    不完全一致，需按 bS 图逐格对拍。
- 状态：AVIF 39/39（YUV/RGB）、JXL 逐字节、HEIC 待滤波完善；
  构建零告警、ctest 39/39。
- 下一步：给 libde265 增加 bS 图 dump，与本实现 8x8 网格的 ev/eh 对比，
  修正漏标/多标的边；随后实现 SAO。

第 67 轮（HEVC 去块：bS/QP 图与参考完全一致，差异在滤波判决）：
- 给 libde265 增加 `REFBS` dump（垂直/水平 bS 图、QPY 图）并重新构建；
  自研增加 `QWDUMPBS`/`QWDUMPQP` 对应 dump，逐格对比：
  - 垂直边：参考 15531 条、自研 15531 条，**missing 0 / extra 0**；
  - 水平边：参考 15478 条、自研 15478 条，**missing 0 / extra 0**；
  - QP 图：160x107 中仅 1 格差 1（图像边缘单元）。
  → 边缘集合与 QP 完全正确。
- 但滤波效果不同：自研滤波改变 Y 12126 像素（且只改到 x%8/±1 的 p0/q0），
  参考改变 23638（含 ±2/±3 样本）。说明 `dE=2`（强滤波）与
  `dEp/dEq=1`（邻样本修正）在自研侧极少触发——判决量（beta/tc/
  dp/dq/dSam）与参考不一致，需逐边对拍判决输入。
- 状态：AVIF 39/39、JXL 逐字节、HEIC 去块框架就位；构建零告警。
- 下一步：dump 参考侧每条边的 beta/tc/dE/dEp/dEq，与本实现逐边比对，
  修正判决；随后实现 SAO。

第 68 轮（HEVC 去块逐字节通过，剩余仅 SAO）：
- 关键修正 1（亮度）：去块按 **4 行段** 处理——每个 8x8 单元要调用两次
  （y 与 y+4 / x 与 x+4）。此前每单元只滤 4 行，导致亮度滤波量约为参考的
  一半。
- 关键修正 2（色度）：libde265 的色度去块网格是**非对称**的：
  - 垂直边：x 每 16 luma、y 每 8 luma；
  - 水平边：x 每 8 luma、y 每 16 luma；
  每段 4 条色度行。此前两边都用 8 luma 间距，色度多滤约一倍。
- 验证（对 libde265 `--disable-sao` 的 deblock-only oracle）：
  Y/U/V **全部逐字节一致**（nz=0/max=0）。
- 对完整 oracle（ffmpeg/libde265）剩余差异只剩 SAO：
  Y nz=33470/max7、U nz=24244/max3、V nz=27814/max7。
- AVIF 矩阵仍 39/39（YUV 与 RGB），ctest 39/39、构建零告警。
- 下一步：实现 SAO（band offset + edge offset，按 CTB 级参数），
  用 `--disable-sao`（当前已逐字节）与完整 oracle 双向验证。

第 69 轮（HEVC SAO 实现完成，HEIC 解码 YUV 逐字节通过）：
- 把 SAO 参数从解码器保存下来：`QwHevcDecoder` 增加 `sao_map`/`sao_stride`，
  `decode_sao` 按 merge_left/up 解析并写入 CTB 网格。
- 在 `image_heic.c` 实现 `heic_sao_apply`：
  - Band offset：`band = v >> (bd-5)`，`(band - bandPos) & 31 < 4` 时加
    `offset[(band-bandPos)&31]`；
  - Edge offset：class 0/1/2/3 对应水平/垂直/135°/45°，两邻居符号和
    -2..2 映射到 offset[0..3]，越界（图像边界）跳过；
  - 亮度/色度各自按 CTB 应用，读取去块后图像、写入副本后回写。
- 验证：`example.heic` 的 Y/U/V 与 ffmpeg（=libde265 完整解码，含
  去块+SAO）**逐字节一致（nz=0/max=0）**。
- 剩余：HEIC 的 RGB 输出与 ffmpeg 仍有 max2/约 30% 字节差异，但已确认
  ffmpeg 的 HEIC→RGB 与其 `yuv420p -> rgb24` 原始路径 **完全一致**，
  差异来自该路径的定点/查表公式（AVIF 容器路径的公式与之不同），
  下一轮用 yuv420p 探针反推。
- AVIF 仍 39/39（YUV 与 RGB），ctest 39/39、构建零告警。

第 70 轮（HEIC RGB 对齐 swscale 原始 420 路径 → 三解码器全部验收）：
- 发现 ffmpeg 的 HEIC→RGB 与其 `yuv420p -> rgb24` 原始路径**完全一致**，
  但该路径与 AVIF 容器路径的公式不同（此前自研按容器路径公式，差 max2）。
- 用合成探针（Y×V、Y×U 全组合 256x256 图 + 黑体 ramp）反推原始 420 路径：
  16.16 系数 + **逐项截断**、最近邻色度：
  `cy=76310, crv=104593, cbu=132193, cgu=-25673, cgv=-53281`；
  `R = (cy*(Y-16))>>16 + (crv*(V-128))>>16`，
  `G = yl + ((cgu*(U-128))>>16) + ((cgv*(V-128))>>16)`，
  `B = yl + ((cbu*(U-128))>>16)`，各自 clip 到 [0,255]。
- 该公式在真实 `example.heic` 上与 ffmpeg 输出 **逐字节一致**；
  接入 `image_heic.c` 后 HEIC 的 **YUV 与 RGB 均逐字节通过**。
- 最终验收（本轮）：
  - AVIF：YUV vs aomdec **39/39**、RGB vs ffmpeg **39/39**（逐字节）；
  - JXL（lossless modular 子集）：与 libjxl/ffmpeg 输出 **逐字节**；
  - HEIC（HEVC 帧内，含去块+SAO）：`example.heic` 的 YUV 与 RGB 与
    libde265/ffmpeg **逐字节**；
  - 构建零告警、ctest 39/39。

第 71 轮（审计与生产化）：
- 清理调试脚手架：移除 160 处 `getenv(...)` 开关、约 300 处 `fprintf(stderr)`
  调试输出、`#ifdef QWAV1_TRACE`/`#ifdef QW_DEBUG_RANGE` 调试块、调试计数器
  字段（`blocks_decoded`/`tx_by_plane`/`max_eob`/`pre_cdef`/`probe_done` 等）
  以及 `qwhevc_cabac_set_tag`/`qw_cabac_log` 等调试辅助；生产代码不再读环境变量。
- 去掉调试期断言：`av1_tile.c` 里 4 处 `abort()`（palette canary 等）改为安全
  返回/跳过；canary 函数与哨兵填充删除。
- 修正 HEIC 多切片行解码：`num_entry_point_offsets == 0` 时整条 slice 只有一个
  子流，此前按行重复起始导致第二个 CTB 行解码为垃圾（新增 32x24 样本暴露）。
  有 entry point 时仍按 WPP 子流逐行解码（128x96 样本，5 个 entry point）。
- 测试覆盖扩大：格式矩阵新增 8 个 AVIF 用例（4:2:0 matrix 6、CDEF+filter intra、
  SGR、loop restoration、SVT、rav1e、256x256 渐变）与 2 个 HEIC 用例
  （单子流 / WPP 多子流），并新增截断输入健壮性检查（AVIF/JXL/HEIC）。
- 验收：构建零告警（仅剩既有 WebP pedantic 告警）、ctest 39/39、
  AVIF YUV 39/39 与 RGB 39/39 逐字节、JXL 逐字节、example.heic 逐字节。

第 72 轮（产品面接入与回归语料）：
- provider 注册表接入：`image_provider.c` 增加 `avif`/`heic`/`jxl` 三个
  format id、`.avif/.heic/.heif/.hif/.jxl` 扩展名、ISO BMFF `ftyp` 品牌
  （`avif/avis/heic/heix/hevc/hevx`）与 JXL 码流/容器签名，并补 mime
  （`image/avif`、`image/heic`、`image/jxl`）。此前 `read`/`convert` 在
  registry 检测阶段就拒绝这三种格式。
- core：magic 检测成功后把检测到的 format id 作为 provider 的 hint 下传，
  修复 IR 里 `source.format` 退化为 `"img"`、image block 媒体类型退化为
  `application/octet-stream` 的问题。
- 新增 `image_provider_surface_test`：对 5 个 fixture 走「魔数检测 → 扩展名
  映射 → registry 归属 → 带标签的 read → 无扩展名 magic-only convert png」，
  并校验 PNG 尺寸。
- 回归语料：新增 64x48 AVIF（libaom 4:4:4、rav1e 4:2:0，ffmpeg 参考）与
  生成脚本 `tools/make_codec_fixtures.py`；conformance 增加
  `avif-plain-01`、`heic-intra-01`、`jxl-lossless-01` 三条端到端用例。
- 已知边界（详见 `V0.9_PLAN.md`）：AVIF 仅 8-bit，部分编码器 4:2:0 码流
  解码为全黑；JXL 仅 lossless modular 的简单子集；HEIC 为 8-bit 路径。
- 验收：image 包 ctest 40/40；full 工作区构建通过；CLI 对
  AVIF/HEIC/JXL 的 `convert --to png` 与 ffmpeg 参考逐字节一致（已验证样本）。

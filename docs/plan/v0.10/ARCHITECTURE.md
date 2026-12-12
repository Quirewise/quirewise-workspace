# 目标架构：严格 DAG 与共享类型

> 状态：Phase 1-4 全部完成（2026-12-08）。全仓 132/132 测试、native 87/87、conformance 323/324 绿。
> 原则：**远视主义；不图简单；不做兼容层；不做临时方案；始终保持有向无环图。**

## 1. 依赖图

```
quirewise-types            ← 所有仓库直接依赖；自身零依赖
    │   status.h (QwStatus, QwError)
    │   format.h (QwFormatId, 转换选项/报告)
    │   page.h   (QwPageImage, QwPageDocument)
    │   runtime.h(QwRuntimeBuffer)
    │
    ├── quirewise-core          IR、IO、注册表、verbs
    ├── quirewise-deflate       RFC 1951/1950/1952
    │     ├── quirewise-lzma    XZ / 7z / LZMA
    │     └── quirewise-png     PNG
    ├── quirewise-crypto        （Phase 2：从 base 切出）
    ├── quirewise-charset       （Phase 2：从 base 切出）
    ├── quirewise-jbig2
    ├── quirewise-ccitt
    ├── quirewise-jpeg
    ├── quirewise-bzip2
    ├── quirewise-jp2
    └── 消费者：txt / pdf / office / ebook / image / page / pdg /
        archive / data / vector / media / xps / cli / conformance
```

规则：

1. 共享类型只在 `quirewise-types` 定义一次；任何包不得再定义同名类型。
2. 每个包显式声明它直接使用/链接的包；允许传递依赖，但禁止环。
3. 不提供兼容层。旧名字、旧前缀、旧桥一律删除，调用方迁移。
4. 破坏性变更可以接受；版本号按语义化版本推进。

## 2. 命名收敛（已完成）

| 旧 | 新 |
|---|---|
| `QwBaseStatus` | `QwStatus`（完整错误分类） |
| `QwBaseFormatId` | `QwFormatId` |
| `QwBasePageImage` 等 | `QwPageImage`、`QwPageAcquireFn`、`QwPageReleaseFn` |
| `QwBaseDocument` | `QwPageDocument` |
| `QwBaseRuntime*` / `qwbase_runtime_*` | `QwRuntime*` / `qw_runtime_*` |
| `quirewise/base/{status,format,page_contract,runtime}.h` | `quirewise/types/{status,format,page,runtime}.h` |

各包内部重复的 `QwPageDocument` typedef 已全部删除（image、archive、data、
media、office、page 六处）。

## 3. 阶段

### Phase 1（完成）：共享类型

- 新建 `quirewise-types`，零依赖，含状态/格式/页面契约/运行时。
- `quirewise-core` 与 `quirewise-base` 改为依赖它；core 的错误分类实现移入。
- 全仓 370 个文件完成 include 与符号迁移；全仓构建绿。
- 验证：full 133/133、native 88/88、conformance 323/324（16,238 checks，
  唯一失败仍为 `oracles` 缺 `expat`）。

### Phase 2（完成）：解散 base

- 抽出 `quirewise-crypto`（MD5/RIPEMD-128/SHA-2/AES/Blowfish/TEA/PDG）。
- 抽出 `quirewise-charset`。
- 删除 `deflate_bridge.c` / `lzma_bridge.c` 与 `compression.h`；archive 等
  直接调用 `qwdeflate_*` / `qwlzma_*`。
- 删除 `quirewise-base` 仓库，所有消费者改为直接依赖 `types` + 所需包。
- 验收：全仓构建、包内测试、conformance 全绿；仓库数 +2、-1。
- 结果：`quirewise-base` 已从工作区删除并在 GitHub 归档；`quirewise-crypto`、
  `quirewise-charset` 成为独立包；bridge 与 `compression.h` 全部删除，
  archive/ebook/image/page/pdf/vector/media 直接调用 `qwdeflate_*` / `qwlzma_*`。
  full 131/131、native 86/86、conformance 323/324。

### Phase 3（完成）：统一公共返回约定

- 所有可失败公共函数返回 `QwStatus`（`types/status.h`），取消 1/0 约定与
  各包私有状态枚举（deflate 的 `QwDeflateInflateStatus`、jp2 的私有状态等
  迁入或映射到 `QwStatus`）。
- 缓冲区统一为 `QwRuntimeBuffer`/显式 out 参数；`free` 统一命名。
- 验收：所有包测试改写后全绿；conformance 不变差。

  进度（2026-12-08）：**全部 8 个编解码包已完成**。`deflate`、`jpeg`、`png`、
  `bzip2`、`jp2`、`ccitt`、`jbig2`、`lzma` 的公共入口都返回 `QwStatus`。
  `jp2` 删除了重复的 `qwjp2_decode_status` 入口并用 `quirewise-types` 替换了
  包内私有状态枚举。`ccitt`/`jbig2`/`lzma` 采用“原实现保留为 static
  `*_impl`（1/0），公共入口映射到 `QwStatus`”的分层方式，避免破坏递归调用、
  过滤器链与位级 helper 的布尔契约。`core` 的 55 个状态函数、各 provider 的注册入口、`pdf` 的 merge/split
  以及 dist 的 `qwc_*` C ABI 都已改为 `QwStatus`；布尔查询保持 `int`。full 131/131、native 86/86、conformance 323/324。

### Phase 4（完成）：image 路径收敛

- 给 `quirewise-jpeg` 补齐 progressive 解码与编码器（以 image 现有实现为
  参考），再用它替换 image 内部的 `jpeg_decoder.c` 与 `jp2_codec.c` shim。
- 删除 image 的重复实现与 shim，使 `quirewise-jpeg`/`quirewise-jp2` 成为
  唯一实现。
- 验收：image 的 49 项测试、JP2 profile matrix（含 RESOURCE_LIMIT 用例）全绿。

  进度（2026-12-08）：JPEG **编解码都已在 `quirewise-jpeg`**（ABI 2）。
  编码：`qwjpeg_encode_rgb8`；解码：`qwjpeg_decode_image`（baseline +
  progressive、1..4 分量、restart、三角形色度上采样）、`qwjpeg_probe`、
  `qwjpeg_parse_dimensions`，`qwjpeg_decode_rgb8` 作为 RGB24 便捷包装。
  image 的 `jpeg_decoder.c`/`jpeg_parser.c`/`jpeg_encode.c` 全部删除，DICOM、
  JNG、TIFF 与页面解码都调用包入口；PDG 也改用包入口。JP2 由
  `quirewise-jp2` 提供唯一解码实现，image 侧只剩 `QwJp2Image ↔ QwPageImage`
  的类型适配层。

## 4. 记录

- 每阶段结束时更新本文档的状态行与 README 的仓库/包计数。
- 重构产生的迁移说明写入 `docs/plan/v0.10/MIGRATION.md`，不写进已发布版本的
  发布说明。

## 5. 收口（2026-12-08）

四个阶段全部完成，位于严格 DAG 上的仓库都直接依赖 quirewise-types（2026-12-12：PDF 的 view/render/raster 三仓合并为 quirewise-pdf-sdk，包数 29 → 27）：

| 阶段 | 结果 |
|---|---|
| Phase 1 | quirewise-types 承载状态/格式/页面契约/运行时类型，零依赖 |
| Phase 2 | quirewise-base 解散为 quirewise-crypto、quirewise-charset；deflate/lzma 兼容桥删除 |
| Phase 3 | 编解码、core、各 provider、PDF 组合入口、C ABI 统一返回 QwStatus；布尔查询保持 int |
| Phase 4 | JPEG 编解码与 JP2 解码各只有一个实现；image 不再有本地实现或类型搬运；QwPageImage 成为共享页面契约 |

为零兼容层做的收尾：删除了 office 中从未实现的转换 API 声明、image 中重复的 JP2 单测，
并把最后两个包（PDG、XPS）显式链接到 Quirewise::Types。

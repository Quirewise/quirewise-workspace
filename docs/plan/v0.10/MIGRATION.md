# 迁移说明：v0.10 的 codec 仓库拆分

> 适用对象：直接链接 `quirewise-base`、`quirewise-pdf`、`quirewise-image`，或在
> 自己的构建里引用 `quirewise/base/*.h` 的下游项目。
> 背景：0.9.0（2026-12-04）之后，四个 codec 从 `quirewise-base` 切出为独立仓库。
> 这些改动**不在** 0.9.0 发布的二进制里，属于下一个版本（0.10）的破坏性变更。

## 1. 头文件与符号对照

| 0.9.0（quirewise-base） | 现在 | 所在包 |
|---|---|---|
| `quirewise/base/jbig2.h`，`qwbase_jbig2_*` | `quirewise/jbig2/jbig2.h`，`qwjbig2_*` | `quirewise-jbig2` |
| `quirewise/base/ccitt.h`，`qwbase_ccitt_*` | `quirewise/ccitt/ccitt.h`，`qwccitt_*` | `quirewise-ccitt` |
| `quirewise/base/jpeg.h`，`qwbase_jpeg_*` | `quirewise/jpeg/jpeg.h`，`qwjpeg_*` | `quirewise-jpeg` |
| `quirewise/base/bzip2.h`，`qwbase_bzip2_*` | `quirewise/bzip2/bzip2.h`，`qwbzip2_*` | `quirewise-bzip2` |
| `quirewise/base/png.h`、`png_decode.h`，`qwbase_png_*` | `quirewise/png/png.h`，`qwpng_*` | `quirewise-png` |
| `quirewise/base/jp2.h`，`qwbase_jp2_*` | `quirewise/jp2/jp2.h`，`qwjp2_*`（页面视图换成 `QwJp2Image`） | `quirewise-jp2` |

`quirewise-base` 不再导出上述五个头文件，也不再定义对应符号。

DEFLATE 与 XZ/7z/LZMA 的实现分别移到了 `quirewise-deflate`（`qwdeflate_*`）与
`quirewise-lzma`（`qwlzma_*`），但 `quirewise-base` 仍保留
`qwbase_compression_*` 这一组历史入口，作为薄兼容层转发到新包，因此 0.9.0 的
这部分 ABI 没有破坏。JP2 的迁移需要同时把 `QwBasePageImage` 换成 `QwJp2Image`。

## 2. CMake 迁移

```cmake
# 之前：一个包
find_package(QuirewiseBase 0.9 CONFIG REQUIRED)
target_link_libraries(app PRIVATE Quirewise::Base)

# 现在：按需添加
find_package(QuirewiseBase CONFIG REQUIRED)      # 基础原语
find_package(QuirewiseJpeg CONFIG REQUIRED)      # 用到 DCT/JPEG 才需要
find_package(QuirewiseJbig2 CONFIG REQUIRED)     # 用到 JBIG2 才需要
find_package(QuirewiseCcitt CONFIG REQUIRED)     # 用到传真流才需要
find_package(QuirewiseBzip2 CONFIG REQUIRED)     # 用到 bzip2 才需要
target_link_libraries(app PRIVATE
    Quirewise::Base Quirewise::Jpeg)
```

`quirewise-pdf` 的包配置会传递这四个 `find_dependency`，所以链接
`Quirewise::Pdf` 的项目只要这些包在 `CMAKE_PREFIX_PATH` 里就能解析，不需要
逐个写 `find_package`。

## 3. 源码迁移

```c
- #include "quirewise/base/jpeg.h"
- qwbase_jpeg_decode_rgb8(data, size, &pixels, &w, &h);
+ #include "quirewise/jpeg/jpeg.h"
+ qwjpeg_decode_rgb8(data, size, &pixels, &w, &h);
```

各包 API 的语义差异值得注意（都在 0.9.0 之后补齐）：

- **jbig2**：`qwjbig2_probe` 新增；解码/编码签名不变。
- **ccitt**：新增 `--invert` 的 CLI 语义；库 API 与原来一致（调用方负责极性）。
- **jpeg**：新增 `qwjpeg_abi_version`；畸形输入现在返回 0 而不是输出部分图像。
- **bzip2**：新增 `qwbzip2_abi_version`；仍然要求调用方给出精确输出长度。

## 4. 行为变更

1. JPEG 解码器在 0.9.0 之后补了段长度与选择子校验（DHT/SOF/SOS/DQT）。此前
   某些畸形流会越界读写；现在一律返回 0。依赖「尽力解码」的下游需要自己处理
   失败。
2. 四个 codec 的编译选项带 `-Wall -Wextra -Wpedantic -Wshadow
   -Wstrict-prototypes -Wmissing-prototypes`，此前 `quirewise-base` 没有开这些
   警告；若下游把它们的源码直接编进自己的工程，可能看到新的警告。
3. 各 repo 的版本号目前统一为 `0.9.0`（首发），后续独立演进，不再与主产品版本
   绑定。

## 5. 不迁移的部分

`quirewise-base` 现在只剩：crypto、charset，以及两组兼容层（DEFLATE 与 LZMA）。
PNG、DEFLATE、JP2、XZ/7z/LZMA 的实现都已移出。

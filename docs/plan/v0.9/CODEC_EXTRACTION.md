# 编解码器切片流程（以 JBIG2 为样板）

> 状态：**样板已跑通，并已复制到第二个格式**（2026-12-07）。
> `quirewise-jbig2`（T.88）与 `quirewise-ccitt`（T.4/T.6）均已从 `quirewise-base`
> 切出为独立公开仓库，各自发布 0.9.0；主仓改为以外部包消费。
> 适用对象：主仓里所有"自包含、可独立演进的单格式解析器/codec"。

## 1. 为什么切

单体仓库的两条天花板：

1. **集成成本**：任何格式想往深里走，都要和其余 30 个格式共享构建、版本与
   测试节奏；
2. **单点带宽**：一个仓库的 CI 与发布被最慢的模块拖住。

切开后每个格式可以独立定版本、独立发版、独立被 OEM 取用（只买它需要的
那几个格式）。

## 2. 判定能不能切

切之前先过这四条，缺一条就别切：

| 条件 | 检查方法 |
|---|---|
| 自包含 | `grep '#include' <codec>.c`，只允许标准库 + 同目录私有头 |
| 依赖少 | 需要别的模块时，依赖必须是"一段可复制的纯算法"（JBIG2 只需要 T.6 的 G4） |
| 有独立语义 | 有自己的输入/输出与失败语义，不是某个 wire format 的辅助 |
| 有可验证语料 | 有 fixture + 外部 oracle 或已知哈希，否则切出去无法自证 |

## 3. 六个步骤

### 步骤 1：抽取与改名

1. 建 `<name>/` 目录骨架：`include/quirewise/<name>/`、`src/`、`src/internal/`、
   `tests/`、`tests/data/`、`tools/`、`docs/`、`cmake/`、`.github/workflows/`。
2. 把 `<name>.c` 与它的私有 `*_inc.h` 复制过去，**去掉宿主前缀**：
   `qwbase_jbig2_*` → `qwjbig2_*`，`QUIREWISE_BASE_JBIG2_ABI_VERSION` →
   `QUIREWISE_JBIG2_ABI_VERSION`。
3. 跨模块依赖改为私有副本：JBIG2 只需要 `qwbase_ccitt_g4_decode`，于是把
   `ccitt.c` + `ccitt_tables.inc` 复制到 `src/internal/mmr.c`，改名为
   `qwjbig2_mmr_*`，头文件只声明实际用到的函数，并删掉用不到的 G3 编解码
   （约 40% 的代码）。
4. **顺手补产品化缺口**：JBIG2 原本必须先知道页面尺寸才能解码，切出时新增
   `qwjbig2_probe()` 与 `qwjbig2_row_bytes()`，并处理 8 字节文件头的
   sequential / random-access 两种组织。这类小改进正是拆分带来的收益。

### 步骤 2：建立独立语料

1. 把 fixture 复制到 `tests/data/<name>/`。
2. 写 `tests/data/PROVENANCE.md`：每个文件的来源、许可证、是否第三方素材。
   **不确定就写"不确定"**，不能编。
3. 数据目录通过环境变量注入（`QW_JBIG2_DATA_DIR`），这样测试不依赖构建目录
   的绝对路径，仓库可以从任意位置构建。
4. 回归测试要能在**不存位图**的情况下自证：JBIG2 用 22 个不同特性的流解码到
   同一张 399x400 位图，断言 FNV-1a 哈希。

### 步骤 3：独立构建与安装

1. 自己的 `CMakeLists.txt`：`project(QuirewiseXxx VERSION 0.9.0)`，
   目标名 `Quirewise::Xxx`，`OUTPUT_NAME quirewise_xxx`。
2. `install()` + `EXPORT QuirewiseXxxTargets` + `QuirewiseXxxConfig.cmake`,
   让外部用 `find_package(QuirewiseXxx CONFIG REQUIRED)` 消费。
3. 警告即错误地开发：`-Wall -Wextra -Wpedantic -Wshadow
   -Wstrict-prototypes -Wmissing-prototypes`。**主仓原本没有开这些开关，
   jbig2.c 藏着 4 处未使用变量**，切出后才暴露——这本身就是收益。

### 步骤 4：独立 CI

1. `ci.yml`：Linux(gcc+clang) / macOS / Windows(MSVC)，跑 build + ctest。
2. 额外加一步 **install-and-consume**：把库装到临时前缀，用一个独立 consumer
   工程 `find_package` + 链接，验证导出配置真的可用。没有这一步，
   `install(EXPORT)` 坏了不会被发现。
3. 无依赖的仓库 CI 不需要 checkout token，也不需要克隆其它包——这是切片最大
   的收益之一。

### 步骤 5：独立发布

1. `zig-release.yml`：用 `zig cc` 交叉编译 CLI 到 7 个目标，`v*` tag 时
   打包 zip + `SHA256SUMS` 并创建 GitHub Release。
2. 发布命令与 CI 保持一致，本地先跑一遍验证：
   ```sh
   zig cc -target x86_64-linux-musl -O2 -std=c11 -Iinclude -Isrc \
     src/jbig2.c src/internal/mmr.c tools/jbig2tool.c -o jbig2
   ```
3. 发布产物必须**实机验证**：本次解压 win-x64 zip 跑了
   `info/decode/encode/decode`，回环位图 SHA-256 一致。

### 步骤 6：主仓改为外部消费

| 位置 | 改动 |
|---|---|
| 宿主包（`quirewise-base`） | 删除 codec 源文件、公共头、测试与 fixture |
| 消费方（`quirewise-pdf`） | 改 `#include` 与符号名；`QUIREWISE_<NAME>_SOURCE_DIR` → `add_subdirectory`，否则 `find_package`；`target_link_libraries(... PRIVATE Quirewise::Xxx)`；安装配置加 `find_dependency(QuirewiseXxx CONFIG)` |
| 测试夹具路径 | 从宿主包 `tests/data` 改指新仓库 `tests/data` |
| `Quirewise-dist/build/CMakeLists.txt` | `qw_add_package(JBIG2 quirewise-jbig2)`，**必须在消费方之前** |
| `Quirewise-dist/tools/build_release.py` | `NATIVE_PACKAGES` 加入新包（SBOM 与 manifest 组件列表） |
| `Quirewise-dist/tools/build_full_dev.py` | `NATIVE` 映射加入新包 |
| `workspace-ci.yml` | 两个 job 的 `clone_repo` 列表都要加 |
| 消费方包的 `ci.yml` | `for repo in ...` 与 `-DQUIREWISE_<NAME>_SOURCE_DIR=` 都要加 |

**顺序很重要**：宿主先删、消费方后改，中间仓库一定编不过；正确顺序是
"抽取 → 独立构建绿 → 消费方接入 → 宿主删除 → 全仓构建绿"。

## 4. 验收清单（本次实测）

| 项 | jbig2 | ccitt |
|---|---|---|
| 独立构建 | 0 error / 0 warning | 0 error / 0 warning |
| 包内 ctest | 3/3 | 3/3 |
| 交叉编译（Zig） | 7/7 目标 | 7/7 目标 |
| GitHub 仓库 | public，`main` | public，`main` |
| CI（linux gcc/clang、macOS、Windows） | 全绿 | 全绿 |
| GitHub Release v0.9.0 | 7 个平台 zip + SHA256SUMS | 7 个平台 zip + SHA256SUMS |
| 发布包实机验证 | win-x64 decode/encode 回环 | win-x64 decode/encode 回环，且与参考 PBM 逐字节一致 |
| 主仓 full CTest | 117/117 | 119/119 |
| 主仓 native CTest | 72/72 | 74/74 |
| 主仓 conformance | 323/324（`oracles` 缺 `expat`） | 323/324（同） |

随后同一套流程又切出 **`quirewise-jpeg`** 与 **`quirewise-bzip2`**（2026-12-08）：

| 项 | jpeg | bzip2 |
|---|---|---|
| 独立构建 / 包内 ctest | 0 warning；3/3 | 0 warning；3/3 |
| 交叉编译（Zig 0.17.1） | 7/7 | 7/7 |
| CI 与 Release | 全绿，8 个附件 | 全绿，8 个附件 |
| 发布包实机验证 | win-x64 解码与参考 PPM 逐字节一致 | win-x64 解压与参考负载一致 |
| 主仓 full / native CTest | 123/123；78/78 | （同一次构建） |

随后又切出 **`quirewise-deflate`**（RFC 1951/1950/1952）与 **`quirewise-png`**：

| 项 | deflate | png |
|---|---|---|
| 独立构建 / 包内 ctest | 0 warning；3/3 | 0 warning；4/4（含依赖 7/7） |
| 交叉编译（Zig 0.17.1） | 7/7 | 7/7（Deflate 源码一并静态编入） |
| CI 与 Release | 全绿，8 个附件 | 全绿，8 个附件（CI 先克隆 deflate） |
| 发布包实机验证 | win-x64 gzip 解码与参考负载一致 | win-x64 解码与 ImageMagick PPM 逐字节一致 |
| 互操作性 | Python zlib 双向接受 | Python zlib 接受我们的 IDAT |

最后切出 **`quirewise-jp2`** 与 **`quirewise-lzma`**：

| 项 | jp2 | lzma |
|---|---|---|
| 独立构建 / 包内 ctest | 0 warning（3 个标记解析器带 scoped `-Wno-type-limits`）；10/10 | 0 warning；4/4 |
| 交叉编译（Zig 0.17.1） | 7/7 | 7/7（Deflate 源码编入） |
| CI 与 Release | 全绿，8 个附件 | 全绿，8 个附件 |
| 发布包实机验证 | win-x64 解码与 OpenJPEG 参考 PGM 逐字节一致 | win-x64 解 XZ 与参考负载一致 |

八次切片合计：主仓少了 8 个内部 codec 实现、多了 8 个公共包和 8 条独立发布流水线。
`quirewise-base` 保留了一组 `qwbase_compression_*` 薄兼容层转发到 `quirewise-deflate`，
因此 0.9.0 已发布的 DEFLATE ABI 没有被破坏。

## 5. 第二次切片新增的经验（CCITT）

第一次（JBIG2）之后补的四条，第二次（CCITT）全部踩到或提前避开，值得写进流程：

1. **CLI 要暴露容器差异，不要替调用方猜。** 传真流既没有尺寸也没有极性：TIFF
   `MinIsBlack` 与 PDF `/BlackIs1=false` 存的是显示像素的补码。工具一开始直接
   输出原始位图，与参考 PBM 差 9600 字节；补 `--invert` 后测试同时覆盖
   「原始极性 = 参考的补码」和「`--invert` 后与参考逐字节一致」。
2. **CI 工作流从旧仓库复制时必须逐字检查负载部分。** 从 jbig2 复制的 `ci.yml`
   里，`install-and-consume` 那段仍包含 `quirewise/jbig2/jbig2.h` 与
   `qwjbig2_*`，Linux 两个 job 因此失败（macOS/Windows 不跑该步骤，掩盖了问题）。
   复制后 grep 一遍旧仓库名。
3. **`zig cc -o <name>` 会精确使用你给的名字。** 第一次发布的两个仓库，Windows
   zip 里是裸的 `jbig2` / `ccitt`，没有 `.exe`，Windows 无法直接执行。修法：
   matrix 增加 `ext`（Linux/macOS 为 `""`，Windows 为 `".exe"`），构建与拷贝都用
   `<tool>${ext}`。**发布后必须解压实机跑一次**，只 zip 存在不算验证。
4. **tag 要打在全绿的提交上。** CCITT 第一次打在 `ci` 尚未修复的提交上，虽然
   代码相同、产物也正确，但发布提交是红的。做法：先在 `main` 上 dispatch 一次
   `zig-release` 验证 7 个目标（`release` job 不是 tag 会自动 skip），再删除旧
   release/tag、在新提交上重打。代价约 8 分钟，换来 tag 与绿 CI 一致。

## 6. 已知的后续项

1. **base 的 ABI 变更**：`quirewise/base/jbig2.h`、`quirewise/base/ccitt.h` 与
   `qwbase_jbig2_*` / `qwbase_ccitt_*` 已移除，属于 0.9.0 发布之后的破坏性变更，
   下一个版本的说明里要写迁移路径。
2. **JBIG2 的 MMR 是 vendored 子集，不是依赖。** 刻意保持零依赖：`src/internal/mmr.*`
   是 `quirewise-ccitt 0.9.0` 的 G4 子集快照，头文件里钉了来源与版本。若 CCITT 的
   G4 代码变更，需要手工同步。没有做成构建依赖，是为了不破坏「单格式 SDK 零依赖」
   这个卖点。
3. **第三个切片建议**：HEIC（LGPL 缺口）→ DjVu（GPL 缺口）→ EXR DWA。
   这两类的商业价值高于 CCITT/JBIG2，因为现有实现要么 GPL 要么体积巨大。
4. **发布自动化还差一步**：目前 `v*` tag 由人工创建；可以换成在 `main` 全绿后
   自动打 tag，但需要先定义「发布提交」的判定标准。

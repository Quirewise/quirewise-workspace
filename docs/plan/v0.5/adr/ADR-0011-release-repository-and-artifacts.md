# ADR-0011：对外发布仓库与产物策略

> 状态：**已接受（Accepted），P4 native flavor 已实现（2026-11-25）**
> 日期：2026-11-24
> 关联：`V0.5_PLAN.md` §5；证据：`docs/reports/V0.5_RELEASE_2026-11-25.md`

## 1. 背景

当前工作区是“源码 + 质量门禁”的形态：

- 代码分布在 20 个嵌套 git 仓库（core/txt/pdf/office/ebook/cli/conformance +
  13 个桥接包），根仓库只跟踪文档；
- 13 个桥接包在 configure 时依赖 `.tmp/v03-install/lib` 下的预编译 v0.3 静态库，
  并用 `objcopy --redefine-sym` 做符号隔离；
- 没有对外发布物：用户无法“下载即用”，C/Python/Zig 消费者没有安装包；
- 没有版本锁定、SBOM、校验和与可复现构建流程。

用户要求新增一个对外发布仓库，自动化发布 CLI 与各种便利包；远端托管暂缓。

## 2. 决策

新增独立仓库 **`quirewise-dist`**（本地路径与源工作区同级），作为唯一的发布编排层：

1. **仓库职责**：superbuild、打包、校验和、SBOM、安装验证、发布 dry-run；
   不承载格式实现，不修改源工作区代码（vendored 快照除外）。
2. **本地优先**：先 `git init` + 初始提交，不配置 remote；发布脚本支持 `--dry-run`，
   远端启用后再接 CI 与上传。
3. **元仓库**：`manifest/components.json` 锁定每个组件的仓库、版本与 commit；
   构建时记录工具链版本，保证可追溯。
4. **产品版本**：`0.5.0` 起与 provider 契约 v2 对齐；所有包版本同步。
5. **产物形态**：
   - CLI：平台压缩包（win/linux/macos）；
   - C SDK：安装前缀 + CMake config + pkg-config + 伞头 + `register_all`；
   - Python：纯 Python ctypes 绑定，wheel 内置平台共享库（`py3-none-<platform>`）；
   - Zig：`build.zig` + `build.zig.zon` + 平台静态库 + extern 声明；
   - 源码包、`SHA256SUMS`、CycloneDX SBOM、`manifest.json`。
6. **两种 flavor**：
   - `native`：core/txt/pdf/office/ebook/cli，14 个 T1 格式、8 个写目标，完全可从源码构建；
   - `full`：加入 13 个桥接 provider，54 providers；需要 vendored v0.3 快照。
   首版优先 `native`，`full` 在桥接包 in-tree 化后补齐。
7. **桥接包 in-tree 化**（前置项）：
   - 在 `vendor/v0.3/` 放入 pinned 源码快照（tag `v0.3.0-rc1`，逐库 commit + MIT 许可）；
   - superbuild 先构建 legacy 静态库，桥接包改为链接 in-tree target；
   - 用源码级符号前缀替代 `objcopy` 硬依赖，使 MSVC 也能构建；
   - 去掉对 `.tmp/` 的任何引用。
8. **验证即发布门槛**：`verify_release.py` 必须在干净目录完成 CLI 运行、C 样例编译、
   Python wheel 安装与 Zig 测试；任一平台失败则阻断发布。

## 3. 备选方案

| 方案 | 结论 |
|---|---|
| 在 20 个包仓库分别发布 | 否：版本漂移、用户需自行组合、无统一 SBOM |
| 直接在源工作区加打包脚本 | 否：混入产品/发布关注点；源工作区根仓库只跟踪文档 |
| 只发 CLI 二进制 | 否：不满足 C/Python/Zig 便利包的目标 |
| 桥接包继续依赖 `.tmp` | 否：源码包对用户不可构建，构建不可复现 |
| 把全部 provider 编进单个共享库 | 部分采用：C SDK 提供 `Bundle` target；仍保留分包库以便裁剪 |

## 4. 影响

- 正面：用户有可安装的 CLI/语言包；版本、SBOM、校验和可追溯；发布可复现；
  桥接包摆脱 `.tmp` 依赖。
- 负面：vendored v0.3 快照增加仓库体积与许可说明负担；多平台/多语言矩阵维护成本；
  `objcopy` 替换需要改 5 个桥接包的构建（data、ebook-extras、office-extras、
  spreadsheet、vector）。
- 风险：无 macOS 签名/公证时用户首次运行会告警；Linux glibc 兼容需固定构建环境；
  Zig 包管理器要求 URL + hash，远端启用前只能本地路径验证。

## 5. 验收

- `build_release.py` 两次产出哈希一致；
- `verify_release.py` 全绿；
- 产物无绝对路径、无 `.tmp`、无本机用户名；
- full flavor 的 `--providers` 快照与源工作区一致；
- `publish.py --dry-run` 输出完整、可复核的上传清单。

## 6. 实现（2026-11-25）

- 仓库位置：`F:\Code\06_Toolbox\Quirewise-dist`（本地 git，无 remote）；
- `build/` superbuild + `bundle/quirewise_capi.[ch]`（C ABI shim）；
- `packaging/{cli,c,python,zig}` 四类载荷，`tools/build_release.py` 与
  `tools/verify_release.py` 已跑通；
- 0.5.0 / win-x64 产物：CLI、C SDK、Python wheel、Zig 包；两次构建 SHA-256 一致；
  CLI 14 providers、C consumer 编译运行、wheel 在干净 venv 安装、Zig `build test`
  全部通过；
- 副产物：把 legacy crypto 源以 OBJECT 库编入 `quirewise-pdf`，C SDK 安装前缀
  不再依赖 `.tmp`；桥接 provider 的 vendoring 留给 P5；
- 未做：远端、代码签名、真实 PyPI 上传、Linux/macOS 产物。

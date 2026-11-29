# Quirewise 文档索引

> 更新时间：2026-11-27。当前产品 0.5.0，v0.6 归并式吸收已完成：
> 16 个源码包，无 `legacy/`、无 `vendor/`、无桥接 shim。
> native 14 providers，full 55 providers / 111 format ids。

## 当前状态与长期文档

| 文档 | 内容 |
|---|---|
| [README.md](../README.md) | 定位、三动词、IR、包表、构建、发布入口 |
| [V0.6_ABSORPTION_COMPLETE.md](reports/V0.6_ABSORPTION_COMPLETE.md) | 吸收完成报告、最终结构、验证与产物哈希 |
| [SECURITY.md](../SECURITY.md) | 支持版本、漏洞报告、威胁模型、资源限制 |
| [RELEASE_NOTES_v0.4.0.md](../RELEASE_NOTES_v0.4.0.md) | v0.4.0 发布说明（历史基线） |

## v0.8 PDF 范围扩展

| 文档 | 内容 |
|---|---|
| [V0.8_PDF_SCOPE.md](reports/V0.8_PDF_SCOPE.md) | 失败输出修复、合并/拆分、PDF/A、CCITT 与验证证据 |
| [ADR-0014](plan/v0.8/ADR-0014-PDF-COMPOSITION.md) | 合并/拆分作为对象级动词 |
| [ADR-0015](plan/v0.8/ADR-0015-PDF-BITONAL-IMAGES.md) | CCITT/PNG 自实现与 PDF/A 配置 |
| [ADR-0016](plan/v0.8/ADR-0016-JBIG2.md) | JBIG2 generic-region 读写、MQ 与 PDF 集成 |

## v0.7 工程化

| 文档 | 内容 |
|---|---|
| [PUBLICATION.md](plan/v0.7/PUBLICATION.md) | 私有仓库清单、PDG/PDZ 公开前检查、测试与上传审批 |
| [PDG_SPLIT.md](plan/v0.7/PDG_SPLIT.md) | PDG/PDZ 拆分为独立私有包，依赖仅 page |

## v0.6 计划与决策（已完成）

| 文档 | 内容 |
|---|---|
| [V0.6_PLAN.md](plan/v0.6/V0.6_PLAN.md) | P0–P6 收口状态、回归命令、最终基线 |
| [ADR-0012](plan/v0.6/ADR-0012-ABSORB_V03.md) | 归并式吸收 v0.3，删除桥接与 vendor |
| [ADR-0013](plan/v0.6/ADR-0013-PDF-DOCUMENT-SCOPE.md) | PDF document 扩展的范围决策 |
| [OWNERSHIP_MATRIX.md](plan/v0.6/OWNERSHIP_MATRIX.md) | v0.3 库 → 目标包映射 |
| [absorb-dryrun.json](plan/v0.6/absorb-dryrun.json) | 吸收工具 dry-run 记录 |

## v0.5 计划与决策（历史）

| 文档 | 内容 |
|---|---|
| [V0.5_PLAN.md](plan/V0.5_PLAN.md) | PDG/PDZ、发布仓库、电子书边界 |
| [V0.5_STATUS.md](plan/V0.5_STATUS.md) | v0.5 执行台账 |
| [ADR-0010](plan/v0.5/adr/ADR-0010-path-read-and-multi-file-page-sources.md) | 路径读取与多文件页面容器 |
| [ADR-0011](plan/v0.5/adr/ADR-0011-release-repository-and-artifacts.md) | 发布仓库与产物策略 |

## v0.4 契约（冻结）

| 文档 | 内容 |
|---|---|
| [IR_V1_SPEC.md](plan/v0.4/IR_V1_SPEC.md) | Document IR v1：四视图、JSON、所有权 |
| [PROVIDER_CONTRACT.md](plan/v0.4/PROVIDER_CONTRACT.md) | Provider 描述符、静态注册 |
| [CONVERSION_MATRIX.md](plan/v0.4/CONVERSION_MATRIX.md) | T1 读写/转换矩阵 |
| [REPAIR_MATRIX.md](plan/v0.4/REPAIR_MATRIX.md) | R1/R2/R3 修复矩阵 |
| [CLI_SURFACE.md](plan/v0.4/CLI_SURFACE.md) | 三动词与选项 |
| [CORPUS_POLICY.md](plan/v0.4/CORPUS_POLICY.md) | 语料、oracle、fuzz、性能预算 |
| [PORTING_MATRIX.md](plan/v0.4/PORTING_MATRIX.md) | v0.3 → v0.4 能力矩阵（历史） |
| [MIGRATION_v0.4.md](plan/v0.4/MIGRATION_v0.4.md) | v0.3 → v0.4 破坏性迁移 |
| [schema/](plan/v0.4/schema/) | IR/provider/corpus JSON Schema |

## 报告

### v0.6 吸收

| 日期 | 报告 | 内容 |
|---|---|---|
| 2026-11-29 | [V0.7_CI.md](reports/V0.7_CI.md) | public CI 全绿；无 token 跑 native，full 需 WORKSPACE_TOKEN |
| 2026-11-28 | [V0.7_PDG_SPLIT.md](reports/V0.7_PDG_SPLIT.md) | PDG/PDZ 独立私有包、55 providers、96/96 CTest |
| 2026-11-27 | [V0.6_ABSORPTION_COMPLETE.md](reports/V0.6_ABSORPTION_COMPLETE.md) | 15 包收口、无 legacy/vendor、native/full 产物 |
| 2026-11-26 | [V0.6_BASELINE.md](reports/V0.6_BASELINE.md) | 吸收基线 |
| 2026-11-26 | [V0.6_ABSORB_BASE_ARCHIVE.md](reports/V0.6_ABSORB_BASE_ARCHIVE.md) | base 7/7、archive 17/17 |
| 2026-11-26 | [V0.6_ABSORB_DATA.md](reports/V0.6_ABSORB_DATA.md) | data 21/21 |
| 2026-11-26 | [V0.6_ABSORB_IMAGE.md](reports/V0.6_ABSORB_IMAGE.md) | image 29/29 |
| 2026-11-26 | [V0.6_ABSORB_VECTOR.md](reports/V0.6_ABSORB_VECTOR.md) | vector 3/3 |
| 2026-11-26 | [V0.6_ABSORB_PAGE.md](reports/V0.6_ABSORB_PAGE.md) | page/pdg/comic 51/51 |
| 2026-11-26 | [V0.6_ABSORB_TEXT.md](reports/V0.6_ABSORB_TEXT.md) | txt + text 21/21 |
| 2026-11-26 | [V0.6_ABSORB_SPREADSHEET.md](reports/V0.6_ABSORB_SPREADSHEET.md) | office + spreadsheet |
| 2026-11-26 | [V0.6_ABSORB_EBOOK.md](reports/V0.6_ABSORB_EBOOK.md) | ebook + extras 38/38 |
| 2026-11-26 | [V0.6_ABSORB_MEDIA.md](reports/V0.6_ABSORB_MEDIA.md) | media + audio/subtitle 25/25 |

### v0.5 / v0.4（历史）

历史报告保留在 `docs/reports/`，包括页面/电子书、full-dev、vendoring 切片、
v0.4 T1 认证与 G0–G7 证据。其中“bridge / vendored / legacy”描述是当时状态，
不代表当前源码树。

## 包文档

每个 `libraries/quirewise-*` 包有独立 README。重点：

- [core](../libraries/quirewise-core/README.md)
- [page](../libraries/quirewise-page/README.md)
- [pdg](../libraries/quirewise-pdg/README.md)
- [office](../libraries/quirewise-office/README.md)
- [media](../libraries/quirewise-media/README.md)

发布仓库 `quirewise-dist` 的安装、产物与流程见该仓库的
`docs/INSTALL.md`、`docs/ARTIFACTS.md`、`docs/RELEASE_PROCESS.md`。

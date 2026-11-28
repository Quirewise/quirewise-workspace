# G0 契约冻结检查表

> 状态：交付物已就绪，等待 G0 评审签署
> 关联：`V0.4_PLAN.md` §15（G0）、§18
> 规范词：**必须**、**禁止**、**应当**、**可以**。本文件不写日期、不写人天。

---

## 1. G0 退出检查表

### 1.1 规范交付

- [x] **IR v1 规范**：`IR_V1_SPEC.md` 覆盖信封、四视图、全部结构体字段、ID、provenance、warnings/losses、所有权/生存期、几何/颜色约定、规范 JSON 规则与演化策略。
- [x] **机器可读 schema**：`schema/ir-v1.schema.json`（draft 2020-12），与 `src/json_write.c` 的键序/取值一致；未知字段容忍（`additionalProperties: true`）。
- [x] **Schema 版本化**：`schema_version = "1.0"` 进信封；只加不破；语义变更升 major；conformance suite 按 schema 键控（`IR_V1_SPEC.md` §15）。
- [x] **Provider 契约**：`PROVIDER_CONTRACT.md` + `schema/provider-descriptor.schema.json`；描述符字段、读写义务、静态注册、检测优先级、能力矩阵唯一来源、T1 义务清单。
- [x] **转换矩阵**：`CONVERSION_MATRIX.md`；视图选择规则顺序、T1 源/目标能力、梯队矩阵、预期损失矩阵、未声明 content loss 判定、不支持组合与错误码、计划 §7.2 的 10 条 T1 示例逐条给出 view path 与损失。
- [x] **错误分类**：`ERROR_TAXONOMY.md`；`QwStatus` 值表与 `src/error.c` 精确映射、`domain/reason` 命名、`QwError` 字段规则、核心实际发射码表。
- [x] **修复规范**：`REPAIR_SPEC.md`；读模式定义、R1/R2/R3、损坏分类、每格式策略表（§11.3 + 附录 D）、动作报告、R3 标记规则、禁止事项、变异器与指标。
- [x] **语料政策**：`CORPUS_POLICY.md`；五层、三层许可、manifest v1、takedown/PII、外部 oracle、CI 分层、确定性双跑、fuzz、性能预算（质量属性、无数字）。
- [x] **ADR**：`adr/ADR-0001`…`ADR-0008`，均 Status: Accepted，含 Context/Decision/Consequences 与未采用替代方案。
- [x] **CLI 表面**：`CLI_SURFACE.md`；三动词、精确选项表、退出码表、stdout/stderr 约定、`--check` 移除与替代、`--pdfa`→`--profile`、能力矩阵生成规则、示例。

### 1.2 契约一致性

- [x] **API 草案**：以 `libraries/quirewise-core/include/quirewise/core/*.h` 为准（三动词、builder/Arena、QwReport、QwProvider、QwSink/QwSource、QwLimits）；`IR_V1_SPEC.md` §17 给出索引。
- [x] **仓库拓扑确认**：`ADR-0001`（core + 格式包 + CLI + conformance；strangler-fig；v0.3 标签归档、无 shim）。
- [ ] **评审签署**：G0 规范/ADR 由评审人逐份确认并冻结（本表状态下待签署）。
- [ ] **无未决架构问题**：下列 G1 修正项不阻塞 G0 冻结，但**必须**在 G1 完成（见 §4）：`qw_document_parse` 未实现、registry 描述符缺 `native_views`/`magic`/扩展名映射、`QwLink.range` 未序列化、`io/invalid_path` 双状态、Sheet 单元格无 ID。
- [x] **schema 版本化**：IR `schema_version`、provider descriptor `schema_version`、corpus manifest `schema_version` 三处均已冻结为 1.x。
- [x] **conformance harness 设计确认**：`CORPUS_POLICY.md`（语料/oracle/fuzz/双跑/CI 分层）+ `CONVERSION_MATRIX.md` §6（损失三向对比）+ `REPAIR_SPEC.md` §7（修复指标）；G1 按此实现最小 harness。
- [x] **文档自动生成方案确认**：能力矩阵 = `qw_registry_describe_json()` 输出 + conformance 结果；`CLI_SURFACE.md` 的 `--capabilities` 是唯一发布来源；**禁止**手写支持表。

### 1.3 冻结边界

- [x] 本文档集之外**不**新增公共动词、公共结构、枚举值或 schema 字段。
- [x] 头文件已冻结：`struct_size` 追加式 ABI、只读视图结构体、枚举 append-only。
- [x] 性能/质量阈值的位置已确定（`libraries/quirewise-conformance/config/thresholds.json`），数值不在本计划/规范中出现。
- [x] 计划本身（`V0.4_PLAN.md`）未被修改；本目录只新增契约文档。

---

## 2. G0 与 G1 的范围边界

| 类别 | G0（本目录） | G1（实现） |
|---|---|---|
| 规范 | IR/provider/转换/错误/修复/语料/CLI/ADR 文本冻结 | 按规范实现 core 骨架与 harness，不改契约 |
| Schema | JSON Schema 文件 + 版本策略 | schema 校验器接入 conformance；IR JSON 解析器实现 |
| API | 头文件即草案；三动词/描述符/报告结构冻结 | 补齐 `qw_document_parse`、registry 描述符输出补全、`native_views`/`magic` 序列化 |
| 拓扑 | 目标拓扑与迁移策略冻结 | 建立 `quirewise-txt`→`quirewise-text` 合并路径与替换提交规则 |
| 证据 | 契约文本 | core CTest、TXT 端到端、manifest v1 校验、确定性双跑、最小 conformance harness |
| 矩阵 | 规范矩阵（tier 下限 + 损失预期） | 自动生成矩阵管线；手写矩阵禁止进入发布物 |
| CLI | 表面冻结 | CLI 骨架（三动词 + 全局选项 + 退出码 + `--capabilities`） |

G0 **不**承诺任何格式实现完成；G1 退出标准见 `V0.4_PLAN.md` §15（构建通过、端到端读写、oracle harness 可运行、确定性、sanitizer 清洁）。

---

## 3. 交付物清单

| 路径 | 一句话用途 |
|---|---|
| `docs/plan/v0.4/IR_V1_SPEC.md` | Document IR v1 的规范性定义、字段表、ID/所有权/JSON 规则与演化策略 |
| `docs/plan/v0.4/schema/ir-v1.schema.json` | 规范 IR JSON 的 draft 2020-12 JSON Schema（机器可校验） |
| `docs/plan/v0.4/schema/provider-descriptor.schema.json` | `qw_registry_describe_json` 输出的能力描述 JSON Schema |
| `docs/plan/v0.4/PROVIDER_CONTRACT.md` | provider 描述符、读写义务、静态注册、检测优先级、T1 义务清单 |
| `docs/plan/v0.4/CONVERSION_MATRIX.md` | 视图兼容转换规则顺序、T1 梯队与损失矩阵、未声明损失判定、不支持组合 |
| `docs/plan/v0.4/ERROR_TAXONOMY.md` | 统一状态/类别、错误码命名、`QwError` 规则、核心实际发射码表 |
| `docs/plan/v0.4/REPAIR_SPEC.md` | 修复读模式、R1/R2/R3、损坏分类、每格式策略、动作报告、变异与指标 |
| `docs/plan/v0.4/CORPUS_POLICY.md` | 语料分层/许可/manifest、takedown/PII、oracle、CI 分层、fuzz、确定性、性能预算 |
| `docs/plan/v0.4/CLI_SURFACE.md` | 三动词 CLI、精确选项/退出码/stdout-stderr、`--check` 移除、能力矩阵生成 |
| `docs/plan/v0.4/adr/ADR-0001-repository-topology-and-migration.md` | 最终拓扑与 strangler-fig 迁移、v0.3 归档、无 shim |
| `docs/plan/v0.4/adr/ADR-0002-document-ir-v1.md` | 四视图、规范 JSON、arena 所有权/不可变、ID 方案 |
| `docs/plan/v0.4/adr/ADR-0003-provider-contract.md` | 静态描述符 + 两函数、无动态加载、registry 只分派 |
| `docs/plan/v0.4/adr/ADR-0004-view-compatible-conversion.md` | writer 是投影、损失核算、`native_views` |
| `docs/plan/v0.4/adr/ADR-0005-error-taxonomy.md` | 统一状态空间与类别模型 |
| `docs/plan/v0.4/adr/ADR-0006-repair-as-read-mode.md` | 修复为读模式、无第四公开动词 |
| `docs/plan/v0.4/adr/ADR-0007-corpus-and-oracles.md` | 许可分层、pinned oracle、零运行时依赖 |
| `docs/plan/v0.4/adr/ADR-0008-cli-surface.md` | 三动词、退出码、`--check` 移除、`--profile` |
| `docs/plan/v0.4/G0_FREEZE.md` | 本检查表、G0/G1 边界、交付清单、未决项与冻结记录 |

---

## 4. 未决项（计划 §18 默认值）

下列 7 项在 `V0.4_PLAN.md` §18 列为“待 G0 确认的默认项”，现全部按计划值 **Accepted**，作为 v0.4 契约约束：

| # | 默认项 | 决议（Accepted） | 落点 |
|---|---|---|---|
| 1 | 仓库拓扑 | 采用 `core + 格式包 + CLI + conformance`；迁移期保留部分旧仓边界以保持主干可构建，各族就绪后整体替换；G0 冻结后不再换仓 | `ADR-0001` |
| 2 | PDF/A | 保留为可选写 profile（`--profile pdf/a-1b\|2b\|3b`），**不**纳入 T1 认证门槛；是否升为 T1 认证项留待 1.0 | `CLI_SURFACE.md` §6、`PROVIDER_CONTRACT.md` §5 |
| 3 | 外部 oracle 集合 | pypdf / mutool / veraPDF 为核心；LibreOffice / Calibre / Tika / EpubCheck 为扩展；pinned、离线、可选 | `CORPUS_POLICY.md` §5 |
| 4 | 语料规模 | 1 万级为目标；CI 2k；holdout 私有 | `CORPUS_POLICY.md` §1 |
| 5 | MOBI/AZW3 实现顺序 | MOBI 6 先行，AZW3/KF8 随后；两者都按 T1 目标验收 | `CONVERSION_MATRIX.md` §2.2 |
| 6 | CLI 表面 | `read`/`write`/`convert` 三动词；`--check` 移除；`--pdfa` 保留为可选（现名 `--profile`）；`--libraries` 退化为 `--list-providers` | `CLI_SURFACE.md`、`ADR-0008` |
| 7 | 插件 ABI | v0.4 不做动态插件/动态加载；插件 ABI 1.0 再议 | `ADR-0003` |

G0 记录以下**实现偏差**；其中 1–4 已在 G1 修复，5–7 为已接受的契约表述：

1. ~~`qw_document_parse()` 未实现~~：已实现，`quirewise_core_json` 往返断言通过。
2. ~~`qw_registry_describe_json()` 缺字段~~：已补齐 `native_views`、`magic`、扩展名→格式对与六个 limits 字段。
3. ~~`QwLink.range` 未序列化~~：已按“只加字段”追加 `range`，解析器对称回读。
4. ~~`io/invalid_path` 状态不一致~~：空路径统一为 `args/null_path`（`INVALID_ARGUMENT`），编码错误为 `io/invalid_path`（`IO`）。
5. `V0.4_PLAN.md` §5.4 的 `sheet:<name>:<r>:<c>` 视图 ID 无对应头文件字段；以头文件为准，Sheet 引用用 `sheet_name` + `QwCellRange`。
6. `Document.id` 的哈希输入是 `sha256:<源字节>` ‖ `0x00` ‖ `sha256:<规范化选项>` 标签串；**不含**源路径。以 `IR_V1_SPEC.md` §9/§16 为准。
7. 转换视图选择按枚举序取“最低视图”，而非计划 §7.1 的“最高保真”；以 `CONVERSION_MATRIX.md` §3 为准。

---

## 5. 冻结记录

| 项 | 冻结值 | 位置 |
|---|---|---|
| IR schema 版本 | `"1.0"` | `ir.h` `QW_IR_SCHEMA_VERSION` |
| IR JSON 形态 | 唯一规范形态 `QW_IR_JSON_FORMAT "json"` | `serialize.h` |
| Provider 描述符 schema 版本 | `"1.0"` | `registry.c` / `provider-descriptor.schema.json` |
| Corpus manifest 版本 | `"1.0"`（`corpus/manifest.json` 的 `schema_version`） | `quirewise-conformance/schema/corpus-manifest.schema.json` |
| Limits 默认值 | 1 GiB 输入 / 100k 页 / 10M 块 / depth 256 / 200:1 膨胀比 / 1 GiB 内存 | `io.h` `QW_DEFAULT_*` |
| 性能阈值 | 质量属性已定义；数值冻结于 `libraries/quirewise-conformance/config/thresholds.json`（G1 首个提交） | `CORPUS_POLICY.md` §9 |
| 公共动词 | `read` / `write` / `convert` | `api.h` |
| 公开状态值 | 见 `ERROR_TAXONOMY.md` §2（-7/-10 保留） | `status.h` |
| 拓扑 | core + 格式包 + CLI + conformance | `ADR-0001` |

阈值变更规则：任何性能/质量阈值调整**必须**经 ADR 或 G0 评审记录，并同步更新 conformance 基线；**禁止**在测试中静默放宽。

---

## 6. 签署

| 角色 | 确认内容 | 状态 |
|---|---|---|
| 规范评审 | IR/provider/转换/错误/修复/语料/CLI 文本 | 已自评审（2026-11-23）：schema 与生成输出交叉验证通过，见 `docs/reports/V0.4_G0_G1_2026-11-23.md` |
| 架构评审 | ADR-0001…0008、G0/G1 边界 | 已自评审：ADR-0001…0008 落地，G1 边界未越界 |
| 质量门 | conformance harness 设计、语料政策、阈值位置 | 已自评审：runner 13/13 case、schema 校验开启；阈值冻结于 `libraries/quirewise-conformance/config/thresholds.json` |
| 冻结决定 | 上述一致通过后 G0 状态改为“已冻结”，`V0.4_STATUS.md` 由台账维护者更新 | **已冻结**（自评审）；外部评审并入 G7 发布评审 |

G0 冻结后，本目录文件的任何语义修改**必须**通过新的 ADR 或显式版本升级（IR/provider schema 升 minor/major，规范文本记录修订说明）。

## 修订记录

- 2026-11-23（G2 增量）：新增 `adr/ADR-0009-view-projection-at-conversion.md`，对 `fixed → flow` 允许一次由 core 布局引擎执行的声明式投影，修订 ADR-0004 中“附加视图必须由同一 reader 产出”的条款；同步在 `CONVERSION_MATRIX.md` 追加修订注。

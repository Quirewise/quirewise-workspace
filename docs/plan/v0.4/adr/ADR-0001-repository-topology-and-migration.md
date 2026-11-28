# ADR-0001：仓库拓扑与迁移策略

- 状态：Accepted（G0 冻结）
- 决策范围：v0.4 全仓库
- 关联：`V0.4_PLAN.md` §13.7、§14；`V0.4_STATUS.md` §2

## 背景

v0.3 有 18 个格式包 + `app` + `external-consumer-template`，同一份私有头（如 `page_document.h`）在多个库重复，`quirewise-pipeline` 硬编码格式分派，手写三态支持矩阵与代码脱节。v0.4 要换成“契约优先的文档读写内核”，但一次性推倒重来会丢掉已验证的格式实现与语料资产。

## 决策

1. **目标拓扑**（最终形态，G0 冻结后不再反复换仓）：
   - `quirewise-core`：IR / 安全 I/O / registry / errors / metrics / loss / layout / repair 框架；
   - 格式包：`quirewise-pdf`、`quirewise-office`、`quirewise-ebook`、`quirewise-text`、`quirewise-image`、`quirewise-archive`、`quirewise-page`、`quirewise-cad`、`quirewise-data`；
   - `quirewise-cli`：三动词 CLI 与组合根；
   - `quirewise-conformance`：语料、oracle、fuzz、指标、矩阵生成；
   - `charset`/`compression`/`crypto`/`font` 作为 core 内部库（或 core 子模块），不作为独立公开包；T3 detect/check 放 core 的 detect 层。
2. **strangler-fig 迁移**：v0.3 的 18 个包在迁移完成前原样保留，主干保持可构建（`app` 与 `external-consumer-template` 现有构建不被破坏）；v0.4 新包位于 `libraries/`，与旧包同名者（如 `quirewise-text`）在该族 v0.4 实现就绪时**整体替换**。
3. **本轮新包**（按 `V0.4_STATUS.md`）：`quirewise-core`、`quirewise-txt`（G1 参考 provider，G2 并入 `quirewise-text`）、`quirewise-cli`、`quirewise-conformance`。
4. **旧 API 处置**：主分支在 G7 前删除旧公共 API、重复私有头、pipeline 硬编码分派、手写三态矩阵；v0.3 以 git 标签归档只读；**不提供 shim、不做双轨 API、不承诺旧消费者可编译**。
5. **依赖方向**：`core ← providers ← cli/conformance`，core **禁止**依赖任何格式包；新包**禁止**依赖 v0.3 包。

## 后果

- 迁移期仓库同时存在两套构建，CI 必须同时保住“旧主干可构建”与“新 core/conformance 通过”，直到各族替换完成。
- 包边界一旦冻结，发布工具（lock/fetch/tag/SBOM）只需改一次。
- 不接受“先兼容旧 API”的折中；旧消费者升级需按破坏性发布说明迁移。
- 同名包整体替换存在一个“切换窗口”：切换提交必须自带完整 conformance 证据，否则保留旧包。

## 替代方案（未采用）

- 18 仓独立演进：协调成本高、重复私有头无法收敛。
- 大爆炸重写：丢失已验证实现与语料，质量回退风险不可接受。

## 修订记录

- 2026-11-23（G2 增量）：`quirewise-txt` 作为文本族 staging 包，已同时承载 TXT/HTML/Markdown 三个
  provider；最终仍按本 ADR 整体替换为 `quirewise-text`，目标拓扑与包名不变。`quirewise-core` 增加
  布局/阅读顺序引擎（`layout.h`），属于 ADR 既定的 core 职责，无拓扑变化。

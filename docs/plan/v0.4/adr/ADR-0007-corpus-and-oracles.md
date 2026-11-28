# ADR-0007：语料与外部 oracle 政策

- 状态：Accepted（G0 冻结）
- 决策范围：质量体系（语料、oracle、fuzz、确定性、性能）
- 关联：`CORPUS_POLICY.md`、`V0.4_PLAN.md` §12

## 背景

v0.3 的测试以自证为主（本仓库解析器读本仓库写出的文件），支持声明无法被外部验证；语料许可/PII 无统一政策，存在法律风险；oracle 与运行时依赖边界不清，容易把第三方运行时带进产品。

## 决策

1. **语料分层**：`ci`（可再分发、2k 级）、`full`（1 万级目标）、`holdout`（私有）、`damaged`（变异 + 真实损坏）、`synthetic`（已知结构 ground truth）。
2. **许可三层**：可再分发（PD/CC0/CC-BY…）/仅本地/仅 hash+URL；manifest v1 字段固定为 `id,url,license,sha256,size,format,category,pii,redistribution,acquired_from,notes`；支持 takedown，PII 必须排除或不可逆脱敏。
3. **外部 oracle 仅开发/CI**：pinned、离线、可选；核心集 pypdf/mutool/veraPDF，扩展 LibreOffice/Calibre/Tika/EpubCheck；**运行时不依赖任何第三方**（零运行时依赖）。
4. **自证不算**：T1 写出认证必须有至少一个非本仓库 oracle 通过；oracle 缺失时用例标 skipped，禁止标 passed。
5. **CI 分层**：fast（构建+单测+ci 语料+核心 oracle）、full（全语料+全 oracle+fuzz+sanitizer+性能）、holdout 私有、发布门（矩阵/许可证/SBOM）。
6. **确定性双跑**：写/转换输出在独立进程中双跑字节比较；IR JSON 双跑 + 往返字节比较。
7. **性能预算按质量属性定义**：阈值冻结在 G0，落在 `libraries/quirewise-conformance/config/thresholds.json`，调整需评审；计划/规范中不写时间估算与人天。
8. **fuzz**：每个 provider 至少 read/repair/write 三个 target；ASan/UBSan/LSan 清洁是发布门。

## 后果

- T1 认证依赖外部证据链（oracle + 语料 + 双跑），自引用测试不再能“假绿”。
- 仓库需要维护 manifest 与许可清单，PR 对语料变更必须带许可/来源字段。
- CI 需要预装/预拉取 oracle；离线环境可运行 fast 层（核心 oracle 可缺失为 skipped），但此时不能出具 T1 认证结论。
- holdout 不进仓库，最终泛化评估在私有环境执行；发布只公开聚合指标。

## 替代方案（未采用）

- 只用本仓库解析器自证：已被 v0.3 的 PDF writer 缺陷证明不可靠。
- 把 oracle 作为运行时依赖：违反零运行时依赖。
- 无限制抓取语料：许可/PII 风险不可控。

# ADR-0005：统一错误分类

- 状态：Accepted（G0 冻结）
- 决策范围：core 与所有 provider 的错误/状态接口
- 关联：`ERROR_TAXONOMY.md`、`status.h`、`src/error.c`

## 背景

v0.3 各库返回各自的整数状态/字符串错误，同一失败在不同层被翻译成不同类别（如“格式错误”被 pipeline 报成“不支持”），调用方无法稳定分支；错误对象不持有字符串，跨调用即失效；部分成功与彻底失败不可区分。

## 决策

1. **一个状态空间**：`QwStatus`（0 与负值）+ `QwErrorCategory`（INPUT/FORMAT/UNSUPPORTED/RESOURCE/IO/SECURITY/INTERNAL）；类别由 `qw_status_category()` 从状态唯一推导（`src/error.c` 是唯一映射实现）。
2. **码与状态分离**：`code` 为稳定 `domain/reason` token（如 `io/exists`、`pdf/xref_corrupt`、`convert/incompatible_views`）；`status` 决定调用方分支，`code` 决定诊断/统计。
3. **`QwError` 完全自持有**：定长缓冲（code 64 / message 512 / location 128 / remediation 256），设置时复制并安全截断，可跨 provider 调用存活。
4. **显式标志**：`recoverable`（换选项可重试）、`partial`（失败前已产生部分结果）；部分恢复的成功路径**禁止**用 error 表达，必须用 warnings/losses/repair actions 标记。
5. **禁止静默与伪造**：禁止静默继续；禁止在诊断字段中写猜测内容；remediation 只写可执行建议。
6. **保留状态值** -7/-10 不复用；新状态追加到 -15 之后并同步名称/类别。
7. **wrapper 例外**：仅 `read/provider_failed`、`write/provider_failed`、`io/read_failed` 允许继承底层状态。

## 后果

- CLI/库消费者可以只按 category 分支（输入错、格式错、不支持、资源、I/O、安全、内部），再按 code 做精确处理/统计。
- provider 不能再自创错误字符串体系；conformance 可校验 code 的稳定性与唯一 `(status, category)`。
- 已发现 `io/invalid_path` 存在双状态（input/io），列为 G1 修正项（拆分 `io/path_encoding`），不在 v0.4 静默兼容。
- 错误对象定长截断可能切断 UTF-8，仅用于诊断，禁止作为控制流/文本解析输入。

## 替代方案（未采用）

- 每个 provider 自带错误码：不可聚合、无法生成统一报告。
- 只有字符串没有状态：程序化分支不可靠。
- 抛异常/abort：C ABI 与零依赖约束下不可接受。

# ADR-0008：CLI 表面（三动词、退出码、--check 移除）

- 状态：Accepted（G0 冻结）
- 决策范围：`quirewise-cli` 公开命令行
- 关联：`CLI_SURFACE.md`、`api.h`、`V0.4_PLAN.md` §13.3、§18

## 背景

v0.3 CLI 是“单动词 + `--to` + `--check`”的多用途转换器，选项随格式增长（`--pdfa`、`--pdf-pages`、`--sheet`、`--audio-track`、`--archive-password`、`--font-file`、`--mdd`…），支持列表写死在帮助文本；`--check` 既做校验又做部分格式探测，语义混杂。v0.4 的 API 只有 read/write/convert 三动词，CLI 必须与之对齐。

## 决策

1. **三动词**：`read`（源 → IR JSON/text/metadata）、`write`（IR JSON → 目标）、`convert`（源 → 目标）。**禁止** `--check` 等附带动词/模式。
2. **选项精确列表**：`--to`、`-o/--out`、`--out-dir`、`--format`、`--json`、`--text`、`--metadata`、`--view`、`--repair`、`--overwrite`、`--profile`、`--password`、`--pages`、`--limits`；全局 `--help`、`--version`、`--list-providers`、`--capabilities`。
3. **退出码**：0 成功；1 操作失败（除 INVALID_ARGUMENT/内部错误外所有 QwStatus）；2 用法错误（含 INVALID_ARGUMENT 与旧选项）；3 内部错误（OUT_OF_MEMORY/INTERNAL）。批量按参数顺序处理，取最严重退出码。
4. **stdout 只放数据，stderr 只放诊断**；二进制目标只有显式 `-o -` 且非 TTY 才写 stdout；文本目标可直接 stdout。
5. **`--check` 移除**：验证内部化为 conformance；用户替代手段为 `read`（只读、不写输出）+ `--json/--metadata/--text`/`--limits`/`--repair`。
6. **`--pdfa` → `--profile`**：保留为可选写 profile（`pdf/a-1b|2b|3b`），不纳入 T1 认证门槛；旧选项退出 2 并提示替代。
7. **`--libraries` → `--list-providers`**：只列出已编译/已注册 provider；能力矩阵由 `--capabilities`（`qw_registry_describe_json`）生成，**禁止**手写支持表或硬编码格式列表。
8. **参数规则**：动词首个、单值选项不可重复、`--` 终止符、`-` 表示 stdin/stdout、`--pages` 为 1 基区间并在 CLI 边界转 0 基 API、`--limits` 映射到 `QwLimits` 六字段。

## 后果

- 脚本迁移是破坏性的：`--check`、`--pdfa`、`--libraries` 及格式专用选项不再可用；旧用户需改用三动词与 `--capabilities`。
- CLI 帮助与文档可以自动生成（provider 列表来自注册表），不再维护手写支持矩阵。
- 退出码与错误分类一一映射，脚本可稳定分支；声明性 loss 不影响退出码，避免“有损但成功”被误判失败。
- `read` 成为公开的只读检查入口，部分承接旧 `--check` 的用途，但不承诺旧语义（如音频 check-only 改为 T3 识别）。

## 替代方案（未采用）

- 保留单动词 + 大量格式选项：与三动词 API 脱节，选项持续膨胀。
- 保留 `--check` 作为兼容模式：与“验证内部化”的决策冲突，且需要维护第二套校验语义。
- 退出码细分到每个 status：脚本兼容成本高，category 已足够分支。

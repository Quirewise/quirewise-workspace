# ADR-0006：修复作为读模式（无第四个公开动词）

- 状态：Accepted（G0 冻结）
- 决策范围：`read`/`convert` 的修复语义与报告
- 关联：`REPAIR_SPEC.md`、`repair.h`、`V0.4_PLAN.md` §6.4、§11

## 背景

v0.3 的修复/校验是散落的附属功能（`--check`、各库的内部 salvage 路径），没有等级、没有恢复报告、无法区分“修复成功”与“部分恢复”。若把修复做成第四个公开动词，会扩大产品面并暗示“修复即编辑”。

## 决策

1. **修复是读路径的模式**：`QwReadOptions.repair_level`（none/R1/R2/R3）；`convert` 通过 `QwConvertOptions.repair_level` 透传。**禁止**新增公开 `repair`/`validate` 动词。
2. **等级**：R1 重建结构、R2 内容打捞、R3 深度重建（尽力）。`read.repair_levels` 声明支持；请求超出时 core 降为 none 并写 `read/repair_unsupported`。
3. **报告**：每个恢复动作写 `QwRepairAction{level, damage, code, detail, confidence}`；成功但部分恢复返回 `QW_OK` + actions + warnings/losses；**R3 结果一律标记**（level=R3 action + `repair/r3_used` warning）。
4. **不做**：不 OCR、不伪造内容、不破解密码、不做磁盘/文件系统恢复、不承诺 100%。
5. **修复产物是普通 Document**：修复信息不进 IR 内容字段（IR v1 无 repair 字段），只存在于 `QwReport`。
6. **验证内部化**：验证是 conformance 质量门禁，不是公开功能；`--check` 移除（ADR-0008）。

## 后果

- 公共 API 面保持三动词；修复能力随 `read_tier` 评级，不污染 `write_tier`。
- 修复读取必须提供 `QwReport`（否则调用者无法得知 R3），契约要求；core 不强制，conformance 视为违背。
- 修复质量可度量（恢复率/输出合法率/误修率）并进入 T1 认证；R3 不作为通过门槛，只要求显式。
- 消费者若只保存 IR JSON 而不保存报告，会丢失修复标记；需要审计的场景必须同时归档报告。

## 替代方案（未采用）

- 独立 `repair` 动词 + 独立产物格式：扩大产品面、与“修复不是编辑”的定位冲突。
- `--check` 改名保留为公开校验：验证属于质量门禁，不是用户功能。

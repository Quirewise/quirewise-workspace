# ADR-0004：视图兼容转换（writer 是投影）

- 状态：Accepted（G0 冻结）
- 决策范围：`write`/`convert` 语义与 loss 计算
- 关联：`CONVERSION_MATRIX.md`、`api.c`、`IR_V1_SPEC.md` §11

## 背景

v0.3 的转换是格式对硬编码路由（如 PDF→DOCX 专门代码），每加一个格式就要乘性增加路由；损失不可见，无法证明“T1 转换没有未声明内容丢失”。

## 决策

1. **转换 = read → IR → write**，没有格式对路由；writer 是投影。
2. **writer 声明三件事**：`accepts`（能消费的视图）、`native_views`（目标原生视图，选视图偏好）、`preserves`（能保留的 feature）。
3. **视图选择顺序**：显式 `view` → `writer.native_views ∩ available`（枚举序最低）→ 文档原生视图 → `available` 中枚举序最低；不兼容返回 `UNSUPPORTED`（`convert/incompatible_views`），不产出猜测结果。
4. **损失显式**：core 按“文档 feature 集 & ~writer.preserves + 跨视图结构损失”自动生成 loss；writer 必须为自身投影造成的额外损失补报；T1 **禁止未声明 content loss**（声明了允许）。
5. **T1 转换族**：Flow→Flow、Fixed→Flow、Flow→Fixed、Presentation→PDF、Sheet→PDF；Sheet/Presentation→Flow 默认 T2。
6. **tier 按方向计算**：read_tier × write_tier × 视图兼容；修复等级属于 read_tier。

## 后果

- 新增格式只需实现投影，不需要为每个源格式写专用路由；组合由视图兼容性判定。
- loss 报告成为一等契约：writer 虚报 `preserves`、或漏报投影损失，都会被 conformance 的“源 feature vs 目标 re-read vs 报告”三向对比抓住。
- 跨视图降级（Sheet/Presentation/扫描件→Flow）被明确标为 T2，用户可区分认证与非认证结果。
- core 的特征检测是损失计算下限（Fixed 文字样式、Sheet 表格结构等存在盲区），writer 自报义务不可省略。

## 替代方案（未采用）

- 每个格式对写转换器：组合爆炸，质量无法逐对认证。
- 让 core 做视图合成（如自动把 Fixed 重排成 Flow）：跨格式的版面理解属于 provider/布局层，core 保持格式无关。
- 仅靠 writer 自述损失：自证不算，必须与 re-read 测量交叉验证。

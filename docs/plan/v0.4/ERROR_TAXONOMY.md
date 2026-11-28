# Quirewise 错误分类（v0.4）

> 状态：G0 冻结
> 规范性来源：`status.h`、`src/error.c`（状态→类别映射的唯一实现）、`report.h`。
> 规范词：**必须**、**禁止**、**应当**、**可以**。

---

## 1. 原则

1. **一个状态空间**：core 与所有 provider 使用同一套 `QwStatus`/`QwErrorCategory`，不再有各自的模糊状态码。
2. **码与状态分离**：`status` 表示失败类别（可程序化分支），`code` 表示稳定原因（`domain/reason`），`message` 给人看。
3. **失败必须可见**：**禁止**静默继续、**禁止**把失败包装成成功；无法完整处理的输入必须产生 error、warning、loss 或 repair action 中的至少一种。
4. **禁止伪造内容**：`message`/`location`/`remediation`/loss detail **禁止**包含猜测出的文档内容。
5. `QwError` 是**完全自持有**的值：所有字符串在设置时复制（`error.c`），可安全跨 provider 调用存活；截断为定长缓冲（见 §5）。

---

## 2. `QwStatus` 值表（与 `error.c` 精确映射）

| 值 | `qw_status_name()` | `qw_status_category()` | 类别名 | 含义/典型场景 |
|---|---|---|---|---|
| `QW_STATUS_OK` (0) | `OK` | `QW_CATEGORY_NONE` | `none` | 成功 |
| `QW_STATUS_ERR_INVALID_ARGUMENT` (-1) | `INVALID_ARGUMENT` | `QW_CATEGORY_INPUT` | `input` | 调用者参数非法（空指针、未知枚举、`struct_size` 过小） |
| `QW_STATUS_ERR_OUT_OF_MEMORY` (-2) | `OUT_OF_MEMORY` | `QW_CATEGORY_INTERNAL` | `internal` | 分配失败 |
| `QW_STATUS_ERR_IO` (-3) | `IO` | `QW_CATEGORY_IO` | `io` | 读/写/seek/flush/fsync/rename 失败、目标已存在 |
| `QW_STATUS_ERR_FORMAT` (-4) | `FORMAT` | `QW_CATEGORY_FORMAT` | `format` | 输入不符合其声称格式、结构非法、检测无匹配 |
| `QW_STATUS_ERR_UNSUPPORTED` (-5) | `UNSUPPORTED` | `QW_CATEGORY_UNSUPPORTED` | `unsupported` | 能力缺失（无 reader/writer、视图不兼容、profile/页范围不支持） |
| `QW_STATUS_ERR_DECODE` (-6) | `DECODE` | `QW_CATEGORY_FORMAT` | `format` | 结构可识别但内容解码失败（压缩流、图像、字体、编码） |
| （-7 保留） | — | — | — | 未分配；**禁止**在 1.x 内复用该数值 |
| `QW_STATUS_ERR_EMPTY` (-8) | `EMPTY` | `QW_CATEGORY_INPUT` | `input` | 输入为空（0 字节） |
| `QW_STATUS_ERR_EXTERNAL_DECODER_REQUIRED` (-9) | `EXTERNAL_DECODER_REQUIRED` | `QW_CATEGORY_UNSUPPORTED` | `unsupported` | 需要未编译进来的外部解码能力 |
| （-10 保留） | — | — | — | 未分配；**禁止**在 1.x 内复用该数值 |
| `QW_STATUS_ERR_RESOURCE_LIMIT` (-11) | `RESOURCE_LIMIT` | `QW_CATEGORY_RESOURCE` | `resource` | 字节/页/块/深度/膨胀比/内存预算超限；注册表满 |
| `QW_STATUS_ERR_CANCELLED` (-12) | `CANCELLED` | `QW_CATEGORY_RESOURCE` | `resource` | 取消回调触发（注意：归类为 resource，不是 input） |
| `QW_STATUS_ERR_SECURITY` (-13) | `SECURITY` | `QW_CATEGORY_SECURITY` | `security` | 加密/口令/不可信内容防护触发 |
| `QW_STATUS_ERR_INTERNAL` (-14) | `INTERNAL` | `QW_CATEGORY_INTERNAL` | `internal` | 不变量破坏、实现缺陷 |
| 其他值 | `UNKNOWN` | `QW_CATEGORY_INTERNAL`（default 分支） | `internal` | **禁止**使用未列出的值 |

`qw_status_category()` 的 default 分支把未知状态归入 `internal`：provider **禁止**依赖该回退，**必须**使用上表值。

---

## 3. `QwErrorCategory`

| 值 | `qw_category_name()` | 调用方语义 |
|---|---|---|
| `QW_CATEGORY_NONE` (0) | `none` | 无错误 |
| `QW_CATEGORY_INPUT` (1) | `input` | 输入/参数问题，换输入或改参数 |
| `QW_CATEGORY_FORMAT` (2) | `format` | 字节不是合法格式或编码 |
| `QW_CATEGORY_UNSUPPORTED` (3) | `unsupported` | 本构建/本 provider 不做 |
| `QW_CATEGORY_RESOURCE` (4) | `resource` | 预算/取消 |
| `QW_CATEGORY_IO` (5) | `io` | 外部 I/O |
| `QW_CATEGORY_SECURITY` (6) | `security` | 安全策略 |
| `QW_CATEGORY_INTERNAL` (7) | `internal` | 实现缺陷/资源耗尽 |

类别由状态唯一决定（`qw_error_set` 自动填充）；**禁止**手工改写成不一致的类别。

---

## 4. 错误码命名约定

### 4.1 形式

```
<domain>/<reason>
```

- `domain`：`^[a-z][a-z0-9_]*$`，取 core 子系统（`io`、`ir`、`json`、`read`、`write`、`convert`、`registry`、`detect`、`repair`、`conformance`）或 provider id（`pdf`、`docx`、`odt`、`pptx`、`odp`、`xlsx`、`ods`、`epub`、`mobi`、`azw3`、`fb2`、`html`、`md`、`txt` 等）。
- `reason`：`^[a-z][a-z0-9_]*$`，动词或名词短语，稳定不随文案变化。
- 全长 ≤ 63 字节（`QW_ERROR_CODE_SIZE = 64`，含 NUL）。
- 示例：`io/exists`、`pdf/xref_corrupt`、`convert/incompatible_views`、`docx/zip_central_directory_corrupt`。

### 4.2 稳定性

- 已发布 code 的语义**禁止**改变；废弃只允许“停止发射”，**禁止**复用同名 code 表示新原因。
- 新 code 追加无需版本变更；只有改变既有 code 语义才需要 provider `version` 递增。
- 一个 code **应当**映射到唯一 `(status, category)`；例外仅限 §4.3 的 wrapper。
- code 大小写敏感、仅小写；**禁止**把可变文本（路径、页码、消息）编码进 code（放 `location`/`message`）。

### 4.3 状态多态的 wrapper（唯一允许的例外）

以下 code 继承底层 `QwStatus`（用于保留失败类别），是契约允许的“状态多态”：

| code | 行为 |
|---|---|
| `read/provider_failed` | 继承 provider 返回状态（`api.c`） |
| `write/provider_failed` | 继承 provider 返回状态（`api.c`） |
| `io/read_failed` | 继承 `QwSource.read` 返回状态（`io.c`） |

其他任何 code 出现两种 status/category 均视为缺陷（见 §11 `io/invalid_path`）。

---

## 5. `QwError` 字段与规则

```c
typedef struct QwError {
    QwStatus status;
    QwErrorCategory category;
    char code[64];
    char message[512];
    char location[128];
    int recoverable;
    int partial;
    char remediation[256];
} QwError;
```

| 字段 | 规则 |
|---|---|
| `status` | 必填，非 0 表示失败；`qw_error_is_set()` 判断 |
| `category` | 由 `qw_error_set()` 从 status 推导，**禁止**手工不一致 |
| `code` | 稳定 token，见 §4；字符串复制入结构体，超长安全截断（可能切在 UTF-8 中间；诊断用途，**禁止**用于控制流/文本解析） |
| `message` | 人可读 UTF-8，一句话说明“发生了什么”；**禁止**包含猜测内容；可含文件/格式名 |
| `location` | 可选定位串，≤127 字节，见 §5.1；无定位时留空字符串 |
| `recoverable` | 0/1，见 §5.2 |
| `partial` | 0/1，见 §5.3 |
| `remediation` | 可选，≤255 字节，给调用者的**可执行**建议（如“pass overwrite to replace the target”“read with repair level R2”） |

### 5.1 location 约定

推荐形式（core 与 provider 统一）：

| 形式 | 用途 | 示例 |
|---|---|---|
| `byte <n>` | 源字节偏移（0 基） | `byte 4096` |
| `page <n>` | 页号（0 基） | `page 3` |
| `object <n>` | 对象号（格式内） | `object 12` |
| `record <n>` | 记录号（MOBI/PDB 等） | `record 7` |
| `entry <path>` | 容器条目 | `entry word/document.xml` |
| `slide <n>` / `sheet <name>!<cell>` | 幻灯片/工作表单元格 | `slide 2`、`sheet Data!B4` |
| `<format-id>` | 格式级问题（core 现有用法） | `pdf` |

core 现有实现中：`read/unsupported_format` 的 location 为格式 id，`write/unsupported_target` 的 location 为目标 id，`read/format_from_hint` 的 location 为 hint 值；提供这些值的语义是“问题所在对象”，上层**禁止**解析它们做分支（用 code/status）。

### 5.2 何时设 `recoverable = 1`

定义：**调用者不改变输入内容、只调整选项/环境后重试同一操作，可能成功**。

- 设置：`io/exists`（带 overwrite 重试）、`io/byte_budget`/`<domain>/limit_*`（提高 limits）、`<domain>/password_required`（提供密码）、`txt/encoding`（用 R2 重读）、`<domain>/page_range_unsupported`（去掉页范围重试）。
- 不设置：格式损坏（`FORMAT`/`DECODE`）、安全拒绝（`SECURITY`）、不支持的视图/profile、`INTERNAL`、`EMPTY`。
- `OUT_OF_MEMORY`：默认 0；provider 若判断为瞬时压力可置 1，但**必须**在 message 说明。
- 默认值 0；core 现有实现未设置该标志（G1 起 conformance 检查关键错误路径的标志合理性）。

### 5.3 何时设 `partial = 1`

定义：**操作没有完成，但已经产生了部分可观察结果或消费/写出了部分数据**。

- 设置：writer 写出部分字节后失败（原子 sink 会丢弃临时文件，但调用方仍需知道发生了部分写）；reader 已填充部分视图后失败（文档不会返回，但 report 里的 warnings/losses 描述已消费部分）；repair 失败但已恢复部分内容。
- 不设置：失败发生在任何副作用之前（如参数校验、目标存在检查、magic 不匹配）。
- **成功**的“部分恢复”**禁止**用 error.partial 表达：那是成功路径，用 `warnings` + `losses` + `QwRepairAction` 标记（见 `REPAIR_SPEC.md`）。

### 5.4 部分结果必须标记（总规则）

1. 只要输出可能不完整，**必须**在 report 中留下可区分的标记：`QwError.partial`（失败路径）或 `warnings`/`losses`/`repair actions`（成功路径）。
2. **禁止**让调用者仅凭“函数返回 0”推断输出完整；完整性事实**必须**从 report/文档 losses 读出。
3. 失败的 `qw_read` 不返回文档（`*out_document = NULL`），**禁止**返回“半文档 + 0”。
4. 失败的 `qw_write` 由原子 sink 丢弃输出；**禁止**留下半成品文件（`io.c` 保证）。
5. `qw_convert` 失败时内部文档被释放，report 保留已发生的 warnings/losses 供诊断。

---

## 6. 不伪造、不静默、可定位（T1 强制）

- **禁止伪造内容**：丢失的文本/图像/表格不得由 writer 或 repair 生成；不得用“占位文本”“猜测标题”填充。
- **禁止静默继续**：任何被跳过/降级/丢弃的内容，**必须**有 warning、loss 或 repair action 之一；空报告 + 成功状态视为缺陷。
- **禁止无定位的格式错误**：`FORMAT`/`DECODE` 类错误**应当**给出 `location`（至少格式级或偏移级），便于语料复现。
- **禁止把 remediation 写成指令注入**：remediation 只描述调用者可采取的动作，不包含要被执行的内容。

---

## 7. 错误发射路径

| 入口 | 失败如何返回 | report 行为 |
|---|---|---|
| `qw_read` | 返回 `QwStatus` 负值；`*out_document = NULL` | 若 `report != NULL`，必须含 `QwError`；不得覆盖已设置的具体错误 |
| `qw_write` | 返回 `QwStatus` 负值 | `report` 可空（core 内部创建临时 report）；非空时必须含 error |
| `qw_convert` | 返回 `QwStatus` 负值 | read/write 共享 report；先发生的具体错误优先保留 |
| `qw_registry_register` | 返回状态；id 重复返回 `QW_STATUS_OK` | 传入 `QwError` 时设置 `registry/*` |
| provider read/write | 返回状态；内部可写 `QwReport` | core 在 provider 返回失败且 report 无 error 时补 `read/provider_failed` 或 `write/provider_failed`，并以 format/target 作为 location |
| `qw_sink_*` | 返回状态；失败细节存 sink | 用 `qw_sink_describe_error()` 取回（`io/exists`、`io/rename_failed` 等） |

`qw_error_set()` 会**清空**旧字段再写入（`error.c`）；`qw_error_set_location/remediation/flags` 单独追加；`qw_report_add_error()` 覆盖 report 中的 error。**禁止**在同一个 error 上混合多次失败（保留最先的具体错误即可）。

---

## 8. 核心已发射错误码（`src/*.c` 实际值）

| code | status | category | 发射位置 | 场景 |
|---|---|---|---|---|
| `read/invalid_argument` | INVALID_ARGUMENT | input | `api.c` | `out_document` 为 NULL |
| `read/invalid_source` | INVALID_ARGUMENT | input | `api.c` | source 为 NULL 或不可读 |
| `read/options_version` | INVALID_ARGUMENT | input | `api.c` | `QwReadOptions.struct_size` 小于本 core |
| `read/out_of_memory` | OUT_OF_MEMORY | internal | `api.c` | 缓冲不可 seek 源失败/guarded source 分配失败 |
| `read/unsupported_format` | UNSUPPORTED | unsupported | `api.c` | 格式已识别但无 reader（location=格式 id） |
| `read/provider_failed` | 继承 | 继承 | `api.c` | provider 返回失败且 report 无更具体 error（location=格式 id） |
| `write/invalid_argument` | INVALID_ARGUMENT | input | `api.c` | document/target/sink 为 NULL |
| `write/options_version` | INVALID_ARGUMENT | input | `api.c` | `QwWriteOptions.struct_size` 过小 |
| `write/unsupported_target` | UNSUPPORTED | unsupported | `api.c` | 无 writer（location=target；带 remediation） |
| `write/view` | INVALID_ARGUMENT | input | `api.c` | 显式 view 值非法 |
| `write/view_not_accepted` | UNSUPPORTED | unsupported | `api.c` | writer 不接受显式视图 |
| `write/view_absent` | UNSUPPORTED | unsupported | `api.c` | 文档不携带显式视图 |
| `write/out_of_memory` | OUT_OF_MEMORY | internal | `api.c` | counting sink 分配失败 |
| `write/provider_failed` | 继承 | 继承 | `api.c` | writer 返回失败且 report 无具体 error（location=target） |
| `convert/invalid_argument` | INVALID_ARGUMENT | input | `api.c` | source/target/sink 为 NULL |
| `convert/options_version` | INVALID_ARGUMENT | input | `api.c` | `QwConvertOptions.struct_size` 过小 |
| `convert/incompatible_views` | UNSUPPORTED | unsupported | `api.c` | 文档视图与 writer accepts 无交集 |
| `read/format_from_hint` | *warning* | — | `api.c` | 检测失败但使用 format_hint（location=hint） |
| `read/repair_unsupported` | *warning* | — | `api.c` | 请求的 repair level provider 不支持（降为 none） |
| `registry/invalid_provider` | INVALID_ARGUMENT | input | `registry.c` | 描述符 NULL 或 id 为 NULL |
| `registry/full` | RESOURCE_LIMIT | resource | `registry.c` | 超过 64 个 provider |
| `registry/invalid_source` | INVALID_ARGUMENT | input | `registry.c` | 检测源为 NULL |
| `registry/invalid` | INVALID_ARGUMENT | input | `registry.c` | `describe_json` 输出缓冲为 NULL |
| `detect/no_providers` | FORMAT | format | `registry.c` | 没有任何 magic 规则 |
| `detect/no_match` | FORMAT | format | `registry.c` | 无 magic 匹配 |
| `io/invalid_path` | INVALID_ARGUMENT | input | `io.c` | 路径参数为 NULL |
| `io/invalid_path` | IO | io | `io.c` | UTF-8→宽字符路径转换失败（**偏差，见 §11**） |
| `io/open_failed` | IO | io | `io.c` | 打不开源文件 |
| `io/out_of_memory` | OUT_OF_MEMORY | internal | `io.c` | 源/缓冲/路径分配失败 |
| `io/read_failed` | 继承 | 继承 | `io.c` | `QwSource.read` 失败 |
| `io/seek_failed` | IO | io | `io.c` / `registry.c` | seek/rewind 失败 |
| `io/write_failed` | IO | io | `io.c` | 写临时文件失败 |
| `io/flush_failed` | IO | io | `io.c` | `fflush` 失败 |
| `io/sync_failed` | IO | io | `io.c` | fsync/`_commit` 失败 |
| `io/exists` | IO | io | `io.c` | 目标已存在且未 overwrite（带 remediation） |
| `io/rename_failed` | IO | io | `io.c` | 临时文件 rename 到目标失败 |
| `io/temp_failed` | IO | io | `io.c` | 无法创建临时输出文件 |
| `io/invalid_source` | INVALID_ARGUMENT | input | `io.c` | source 为 NULL/不可读 |
| `io/byte_budget` | RESOURCE_LIMIT | resource | `io.c` | 输入超过 `limits.max_bytes` |
| `ir/out_of_memory` | OUT_OF_MEMORY | internal | `ir.c` | builder/arena/视图分配失败 |
| `ir/invalid_builder` | INVALID_ARGUMENT | input | `ir.c` | builder 为 NULL |
| `ir/finalized` | INVALID_ARGUMENT | input | `ir.c` | builder 已 finish 后重复 finish |
| `json/invalid_argument` | INVALID_ARGUMENT | input | `json_read.c` | `out_document` 为 NULL |
| `json/null` | INVALID_ARGUMENT | input | `json_read.c` | JSON 输入为 NULL |
| `json/not_implemented` | UNSUPPORTED | unsupported | `json_read.c` | IR JSON 解析未实现（G1 补齐后删除） |

参考 provider（`libraries/quirewise-txt`）已发射：

| code | 类型 | 场景 |
|---|---|---|
| `txt/encoding` | error FORMAT | 非法 UTF-8（location=`byte <n>`；带 remediation：用 R2 重读） |
| `txt/invalid_utf8` | warning | R2 下替换了非法字节 |
| `txt/replace_invalid_utf8` | repair action code | R2 编码修复动作 |

---

## 9. G1 起 provider 必须使用的保留码

以下 code 在 G0 冻结为**规范 token**，provider 在对应场景**必须**使用（不得自创同义码）：

| code | status | 场景 |
|---|---|---|
| `<domain>/password_required` | SECURITY | 加密输入未提供密码 |
| `<domain>/password_incorrect` | SECURITY | 密码错误 |
| `<domain>/page_range_unsupported` | UNSUPPORTED | 不支持 `page_first/page_last` |
| `<domain>/profile_unsupported` | UNSUPPORTED | 不支持请求的 `profile` |
| `<domain>/limit_bytes`、`limit_pages`、`limit_blocks`、`limit_depth`、`limit_inflate`、`limit_memory` | RESOURCE_LIMIT | 具体预算超限（优先于笼统 `RESOURCE_LIMIT` 无码） |
| `<domain>/truncated` | FORMAT | 结构性截断且未请求/未支持修复 |
| `<domain>/unsupported_feature` | UNSUPPORTED | 输入含本 provider 不支持的必要特性（**禁止**静默跳过） |
| `repair/r3_used` | *warning* | 使用 R3 深度重建（见 `REPAIR_SPEC.md`） |
| `conformance/<subject>` | FORMAT/INTERNAL | conformance 发现契约违背（仅测试链路） |

---

## 10. 与 CLI/报告的映射

- CLI 退出码映射见 `CLI_SURFACE.md` §4：`INVALID_ARGUMENT` → 2；`OUT_OF_MEMORY`/`INTERNAL` → 3；其余失败 → 1。
- `report` 中同一操作只保留**一个** `QwError`（最先的具体错误）；warnings/losses/repair actions 可多条。
- `convert` 的 error 保留“最具体”的一次失败：provider 失败优先于 core wrapper；wrapper 只在 report 尚未含错误时补写。

---

## 11. 已知偏差与 G1 修正项

1. **`io/invalid_path` 状态不唯一**：`io.c` 中既以 `INVALID_ARGUMENT`（路径为 NULL）发射，也以 `IO`（UTF-8→宽字符转换失败）发射，违反“一个 code 唯一 `(status, category)`”。G1 修正：拆为 `io/invalid_path`（`INVALID_ARGUMENT`）与 `io/path_encoding`（`IO`）；修正前 conformance 不得把二者混为一类。
2. **保留状态值 -7/-10**：枚举存在空洞（历史原因），契约冻结为“保留、禁止复用”；新状态只能追加到 -15 之后并同步 `qw_status_name`/`qw_status_category`。
3. **core 未设置 recoverable/partial**：现有 core 错误路径只设 status/code/message/location/remediation；`recoverable`/`partial` 恒为 0。G1 起 provider 必须按 §5.2/§5.3 设置，conformance 抽查关键路径。
4. **`json/not_implemented`**：G1 实现 IR JSON 解析后**必须**从有效代码表中移除（保留 code 字符串仅为历史兼容，不再发射）。

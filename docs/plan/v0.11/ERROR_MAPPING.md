# 错误码 → 应用动作映射（R12）

> 适用范围：所有 Quirewise 库的公开 API。应用层不需要记忆每个负值状态码，
> 只按 `qw_status_action()` 返回的动作分支即可。

## 1. 权威映射

| 状态码 | 值 | 分类 `qw_status_category` | 动作 `qw_status_action` | token | 应用应做什么 |
|---|---|---|---|---|---|
| `QW_STATUS_OK` | 0 | `NONE` | `QW_ACTION_NONE` | `none` | 继续 |
| `QW_STATUS_ERR_INVALID_ARGUMENT` | -1 | `INPUT` | `QW_ACTION_FIX_INPUT` | `fix_input` | 检查调用参数；属于编程错误，记日志并修正调用 |
| `QW_STATUS_ERR_OUT_OF_MEMORY` | -2 | `INTERNAL` | `QW_ACTION_REDUCE_RESOURCE` | `reduce_resource` | 降低分辨率/页数/批大小后重试 |
| `QW_STATUS_ERR_IO` | -3 | `IO` | `QW_ACTION_RETRY` | `retry` | 瞬时 I/O：退避重试；持续失败则报“无法读取文件” |
| `QW_STATUS_ERR_FORMAT` | -4 | `FORMAT` | `QW_ACTION_REJECT_INPUT` | `reject_input` | 输入不是合法文档：拒绝并提供 `error.message` |
| `QW_STATUS_ERR_UNSUPPORTED` | -5 | `UNSUPPORTED` | `QW_ACTION_SKIP_FEATURE` | `skip_feature` | 跳过该特性（如图像/字体/注释），其余照常 |
| `QW_STATUS_ERR_DECODE` | -6 | `FORMAT` | `QW_ACTION_REJECT_INPUT` | `reject_input` | 数据损坏：拒绝或降级为空白内容 |
| `QW_STATUS_ERR_EMPTY` | -8 | `INPUT` | `QW_ACTION_FIX_INPUT` | `fix_input` | 空输入：提示用户选择非空文件 |
| `QW_STATUS_ERR_EXTERNAL_DECODER_REQUIRED` | -9 | `UNSUPPORTED` | `QW_ACTION_SKIP_FEATURE` | `skip_feature` | 需要外部解码器：跳过或接入外部解码 |
| `QW_STATUS_ERR_RESOURCE_LIMIT` | -11 | `RESOURCE` | `QW_ACTION_REDUCE_RESOURCE` | `reduce_resource` | 超出预算：降低 `scale`/viewport/`max_pixels` 或允许截断 |
| `QW_STATUS_ERR_CANCELLED` | -12 | `RESOURCE` | `QW_ACTION_REDUCE_RESOURCE` | `reduce_resource` | 用户取消或主动中止：停止并清理 |
| `QW_STATUS_ERR_SECURITY` | -13 | `SECURITY` | `QW_ACTION_REAUTHENTICATE` | `reauthenticate` | 需要密码/解锁：请求凭据后重试 |
| `QW_STATUS_ERR_INTERNAL` | -14 | `INTERNAL` | `QW_ACTION_REPORT_BUG` | `report_bug` | 内部缺陷：携带 `QwError` 上报 |

新增状态码时必须同步更新本表与 `quirewise_types_status_test`，否则测试失败。

## 2. 与 `QwError` 的配合

`qw_error_set()` 会同时填充：

- `status`：上表的负值；
- `category`：`qw_status_category()` 结果；
- `code`：稳定机器码，如 `pdf/xref_corrupt`、`io/open_failed`；
- `message`：面向人的描述；
- `remediation`：可选修复建议（应用可直接展示）；
- `location`：可选定位（页号、对象号）；
- `recoverable` / `partial`：是否可继续、输出是否部分有效。

推荐流程：

1. 取 `status` → `action`；
2. 若 `action == SKIP_FEATURE` 且 `error.partial`，继续渲染其余内容；
3. 若 `action == REDUCE_RESOURCE`，用更小预算重试一次；
4. 其他情况按上表处理，并把 `error.code/message/remediation` 原样记录。

## 3. 与渲染/光栅 API 的对应

| 场景 | 典型状态 | 动作 | 应用处理 |
|---|---|---|---|
| 页面超出 `max_pixels` 且 `allow_truncated=0` | `ERR_RESOURCE_LIMIT` | `REDUCE_RESOURCE` | 降低 scale 或允许截断 |
| 加密文档未解锁 | `ERR_SECURITY` | `REAUTHENTICATE` | 请求密码后重试 |
| 未知字体/不支持的图像编码 | `ERR_UNSUPPORTED` | `SKIP_FEATURE` | 跳过该对象，其余正常绘制 |
| 损坏的交叉引用表 | `ERR_FORMAT` | `REJECT_INPUT` | 拒绝打开或提示修复 |
| 缩略图参数为 0 | `ERR_INVALID_ARGUMENT` | `FIX_INPUT` | 修正调用参数 |

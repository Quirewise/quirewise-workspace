# ADR-0010：路径读取与多文件页面容器

> 状态：**已接受（Accepted），P1–P3 已实现（2026-11-25）**
> 日期：2026-11-24
> 关联：`V0.5_PLAN.md` §2、§3、§4；`PROVIDER_CONTRACT.md`；`IR_V1_SPEC.md`；
> 证据：`docs/reports/V0.5_PAGE_2026-11-25.md`

## 1. 背景

v0.4 的 provider 只通过 `QwSource`（字节流 / 文件）读取输入。这个模型覆盖了绝大多数
单文件格式，但页面族有两类输入天然是多文件的：

1. **PDG 书**：真实 PDG 书是一个目录（`0001.pdg`、`0002.pdg`…），不是单文件；
2. **PDZ 的 `0x1A` 容器**：页面切分不写在容器里，而写在同目录的 `inforule.dat`
   （BKRT）sidecar 中；provider 只有字节时无法定位 sidecar。

当前 CLI 对目录输入直接失败；PDZ 只能“猜”页序，真实 `0x1A` 容器在桥接层返回
`UNSUPPORTED`。把多文件逻辑放到 CLI 会绕开 provider 契约与 conformance，无法验证
“格式能力”，也不利于库消费者。

## 2. 决策

在 provider 契约中增加**可选的路径读取能力**，并新增核心路径 API。

### 2.1 数据结构

路径读取能力使用**独立描述符与注册表**，作为 `QwProvider` 的可选扩展：

```c
typedef struct QwPathReadDesc {
    const char *provider_id;      /* 绑定到哪个 provider */
    const char *const *formats;   /* 该 path reader 接受的格式 id */
    size_t format_count;
    uint32_t views;               /* QW_VIEW_MASK(...) */
    QwTier tier;
    QwQuality quality;
    uint32_t repair_levels;
    int (*probe)(const char *utf8_path);   /* 可空 */
    QwProviderPathReadFn run;
} QwPathReadDesc;

QW_API int qw_registry_register_path_reader(const QwPathReadDesc *desc,
                                            QwError *error);
```

- 选择实现方式时放弃了“在 `QwProvider` 末尾追加字段”：工作区有 40 余个位置初始化
  的静态描述符，追加字段会产生大量 `-Wmissing-field-initializers` 噪声并改变 ABI；
  独立注册表在保持 ABI 的同时仍把能力纳入 provider 契约与 `--providers` 矩阵。
- `probe` 返回 1/0：目录/文件是否像该 provider 的输入；为空表示只按 `--format` 选择。
- `run` 必须自己完成目录枚举、页序、sidecar 查找与错误分类。
- 注册按 `provider_id` 去重；同一 provider 只能有一个 path reader。
- 该能力随 **v0.5.0** 发布；0.4 的字节 API 与描述符布局保持不变。

### 2.2 核心 API

```c
QW_API int qw_read_path(const char *utf8_path, const QwReadOptions *options,
                        QwDocument **out_document, QwReport *report);
QW_API int qw_convert_path(const char *utf8_path, const char *target,
                           const QwConvertOptions *options, QwSink *sink,
                           QwReport *report);
```

规则：

1. `path` 为普通文件时，等价于 `qw_source_file` + `qw_read`；
2. `path` 为目录时，只有声明了 `path_read` 的 provider 可处理；
3. 选择顺序：显式 `--format` → provider `probe` → `UNSUPPORTED`；
4. 目录读取的限制沿用 `QwLimits`（`max_pages` 上限页数，`max_bytes` 上限总字节），
   超限返回 `RESOURCE`；
5. 路径输入同样要求确定性：同一目录、同一选项两次读取字节一致（页序稳定）。

### 2.3 CLI

- `quirewise read DIR --format pdg --pages 2-3`；
- `quirewise convert DIR --to pdf -o book.pdf --format pdg`；
- `-`（stdin）保持字节路径，不支持目录；
- 没有 `--format` 且没有 provider 命中 `probe` 时：`error: directory input needs --format`
  （退出码 2）。

### 2.4 契约与 schema

- `PROVIDER_CONTRACT.md` 增加 `path_read` 小节：义务、禁止、错误码；
- `provider-descriptor.schema.json` 增加可选 `path_read` 对象；
- `--providers` 输出 `"read_path": {"views": [...], "tier": "T2", ...}`；
- conformance 增加“目录/路径”用例类型：`expect.path_read_ok`、`expect.pages`。

## 3. 义务

- provider 必须只读显式列出的文件（非递归），不得跟随符号链接目录；
- 页序必须确定；无法确定时用数字序并在报告中 warning；
- 单页解码失败不得中断整本，除非全部失败；
- 不得伪造页数；`metadata.page_count` 必须等于实际产出的页数；
- 目录读取同样报告 provenance（路径作为 source）、warnings、losses。

## 4. 备选方案

| 方案 | 结论 |
|---|---|
| CLI 枚举 + 合并文档 API | 否：格式逻辑落在 CLI，provider 不可测；仍需新增 merge API |
| `book.json` 索引文件 | 否：用户负担；真实 PDG 书没有索引 |
| 仅靠 `options->source_path` 读 sidecar | 部分可行（PDZ），但目录书无解；作为补充而非主方案 |
| 虚拟 ZIP 容器 | 否：隐式容器，诊断与文档都变复杂 |

## 5. 影响

- 正面：PDG 目录书、PDZ sidecar 都能以“格式能力”的形式声明和测试；
  未来“图片序列/扫描页目录”可复用同一机制。
- 负面：新增一套注册表与 API；需要同步 schema、契约文档、conformance 与 CLI；
  目录输入引入文件系统遍历，需要限制与安全约束。
- 迁移：0.4 的字节 API 与 `QwProvider` 布局不变；新增 API 与可选能力，
  产品版本随 v0.5.0 发布。

## 6. 实现（2026-11-25）

- `quirewise-core`：`QwPathReadDesc`、`qw_registry_register_path_reader()`、
  `qw_read_path()`、`qw_convert_path()`、目录枚举与 fingerprint；
- `quirewise-page`：`pdg` path reader（目录书 + `--pages`）、`pdz` 成员直读；
- CLI：目录输入 + `--format`，页面范围对页面容器生效；
- 证据：`docs/reports/V0.5_PAGE_2026-11-25.md`（CTest 35/35、conformance
  109/109 cases、5,080 checks）。

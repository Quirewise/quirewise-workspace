# Quirewise v0.4 破坏性迁移说明

> 状态：v0.4.0 发布
> 原则：无 shim、无双轨、无旧头（ADR-0001）。v0.4 与 v0.3 不共享 ABI/API。
> 状态：v0.3 已从工作区移除（2026-11-23），本文件保留为消费者迁移参考。

---

## 1. 迁移性质

v0.4 是**破坏性契约重写**，不是增量升级：

- 公共 C API 全部替换为 `quirewise/core/*.h` 与各 provider 的静态描述符；
- 旧的 `Quirewise::Runtime`、`Quirewise::Document`、`Quirewise::Pipeline` 等
  目标不再由 v0.4 提供；
- CLI 从 v0.3 的 `quirewise INPUT --to ...` 单动词模型改为
  `read` / `write` / `convert` 三动词；
- IR JSON、provider 描述、修复模型都是新契约，v0.3 输出不能作为 v0.4 输入；
- 不提供兼容层、旧头文件或双写路径；v0.3 代码树已从工作区删除。

## 2. CLI 映射

| v0.3 用法 | v0.4 用法 | 说明 |
|---|---|---|
| `quirewise in --to txt -o out` | `quirewise convert in --to txt -o out` | 显式 `convert` 动词 |
| `quirewise in --check` | `quirewise read in --json` 或 conformance | 校验不是公开动词 |
| `quirewise in --to pdf --pdf-reflow` | `quirewise convert in --to pdf` | Fixed→Flow 投影由 core 统一处理 |
| `quirewise in --to pdf --font-file F` | 暂不支持 | v0.4 PDF 写入使用 base-14 字体 |
| `quirewise in --repair`（旧隐含） | `quirewise read in --repair R1|R2|R3` | 修复是 read 选项 |
| — | `quirewise write IR.json --to target -o out` | 新增 IR 直接写 |
| — | `quirewise --providers` | 自动能力矩阵 |
| — | `quirewise read in --text -o out.txt` | 新增文本投影 |

退出码统一为：0 成功、2 用法/输入、3 不支持、4 格式、5 IO、6 资源、
7 内部、8 取消、9 安全。

## 3. C API 映射

| v0.3 | v0.4 |
|---|---|
| `Quirewise::Runtime` 缓冲区/状态 | `quirewise/core/base.h`、`buffer.h`、`report.h` |
| `Quirewise::Document` 读取/转换 | `quirewise/core/ir.h`、`api.h`、`provider.h` |
| 各格式 `Qw*Reader/Writer` 句柄 | 静态 `QwProvider` 描述符 + `read.run` / `write.run` |
| 转换管线 `Quirewise::Pipeline` | `qw_convert`（core 投影 + 注册表解析） |
| 报告/统计 | `QwReport`（warnings、losses、repair actions、metrics） |

消费者迁移步骤：

1. 用 `find_package(QuirewiseCore CONFIG REQUIRED)` 和对应 provider 包替换旧目标；
2. 把读取调用改为 `qw_read(source, &options, &doc, report)`；
3. 把写出/转换改为 `qw_convert(document, target, options, sink, report)`；
4. 用 `qw_document_flow/fixed/presentation/sheet` 读取视图；
5. 编译期会暴露所有旧符号，逐项替换，不提供兼容垫片。

## 4. 输出与语义差异

- 输出字节不保证与 v0.3 相同；确定性以 v0.4 自身双跑字节一致为准；
- v0.3 的隐式图片/字体嵌入不再保证：v0.4 writer 以 `preserves` 声明能力，
  未保留的内容必须出现在 `losses`；
- PDF 默认按 Fixed→Flow 投影重排，扫描件文本层缺失时输出空文本并给出 loss；
- MOBI/AZW3 的图片仅保留 alt 文本；TXT 只保留文本；
- v0.3 的 `--pdf-reflow` 等开关删除，相关行为成为默认投影或显式 loss。

## 5. 当前拓扑（v0.4-only）

```text
libraries/quirewise-core
libraries/quirewise-txt
libraries/quirewise-pdf
libraries/quirewise-office
libraries/quirewise-ebook
libraries/quirewise-cli
libraries/quirewise-conformance
```

- v0.3 的 `app/`、`external-consumer-template/` 与 17 个旧 library 已删除；
- v0.4 的 CLI 名为 `quirewise`，是工作区唯一构建目标；
- v0.4 tag 覆盖 `libraries/quirewise-*` 与文档。

## 6. 切换检查表

- [x] v0.4 全部包独立构建/安装通过；
- [x] T1 读/写/转/修、外部 PDF oracle、确定性、资源限制通过；
- [x] conformance 79/79（提交语料）与 10k 级 full 语料通过；
- [x] fuzz/sanitizer 清洁；
- [x] 文档、SBOM、许可证清单、安全政策就绪；
- [x] v0.3 代码、旧文档与旧报告已从工作区移除；
- [ ] 打包层切换（由发布工程执行，不在本仓库内完成）。

## 7. 回滚

v0.3 代码已不在工作区。如需回滚，只能使用 v0.3 的归档 tag/外部备份重新安装；
本工作区不再提供 v0.3 源码或构建目标。v0.4 与 v0.3 无共享状态，回滚不需要
数据迁移。

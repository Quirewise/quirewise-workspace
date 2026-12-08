# 发布与公开范围

> 状态：**27 个仓库 public，`quirewise-pdg` 保持 private**。PDG/PDZ 代码不公开。
> 上传/公开必须由项目所有者明确批准；本文件不是上传授权。

## 1. GitHub 仓库

当前有 **28 个仓库**：27 个 public，`quirewise-pdg` private。`quirewise-base` 已归档。

```text
quirewise-workspace   # 元仓库：docs、tools、CI
quirewise-core
quirewise-base
quirewise-txt
quirewise-pdf
quirewise-office
quirewise-ebook
quirewise-image
quirewise-page         # DjVu/UVZ/CAJ/CEB + comic
quirewise-pdg          # PDG/PDZ（私有，唯一依赖 page）
quirewise-archive
quirewise-data
quirewise-vector
quirewise-media
quirewise-xps
quirewise-cli
quirewise-conformance
quirewise-dist
quirewise-jbig2         # 独立 codec 仓库（2026-12 切片样板）
quirewise-ccitt         # 独立 codec 仓库
quirewise-jpeg          # 独立 codec 仓库
quirewise-bzip2         # 独立 codec 仓库
quirewise-deflate       # 独立 codec 仓库
quirewise-png           # 独立 codec 仓库
quirewise-jp2           # 独立 codec 仓库
quirewise-lzma          # 独立 codec 仓库
```

owner 在上传前确认：当前登录账号对 `Quirewise` organization 有 admin 权限，
同时存在 `NeoZedAtlas` 个人账号。CI 使用 `github.repository_owner`，
同一套工作流可以放到任一 owner 下。

公开仓库的 CI 默认匿名 checkout 同 owner 的 public 依赖。设置
`WORKSPACE_TOKEN`（fine-grained PAT，权限 `Contents: read`）后，私有仓库
`quirewise-pdg` 可被拉取，启用 55-provider 的 PDG/PDZ 专项与完整 conformance；
没有 token 时公开 CI 仍构建 full（54 providers，无 PDG/PDZ），并运行排除
`pdg`/`pdz` 的 public conformance。

## 2. PDG/PDZ 分布审计

拆分后：

| 位置 | 内容 |
|---|---|
| `quirewise-pdg` | 全部 PDG/PDZ reader、crypto、render、fixtures、7 条专项测试 |
| `quirewise-page` | 仅通用 page/comic，不含 PDG/PDZ 代码 |
| `quirewise-base` | PDG crypto 与 `qwbase_crypto_pdg_*` 已移出 |
| `quirewise-conformance` | 4 个 PDG/PDZ 夹具（synthetic、CC0-1.0、redistributable），无第三方内容 |

**当前状态（2026-11-29）**：17 个仓库已 public，`quirewise-pdg` 保持 private。

1. `quirewise-pdg` 仍为 private；PDG/PDZ 实现不公开。
2. `quirewise-conformance` 的 PDG/PDZ 夹具已完成复核（2026-11-29）：4 个文件均为
   `synthetic` / `synthetic-generator`、CC0-1.0、`redistributable`，大小 109–379 字节，
   不含第三方版权内容；保留在公开仓库，不涉及 PDG/PDZ 实现代码。
3. 18 个仓库的 git 历史已重写为单提交，旧历史不再随仓库公开。
4. 后续可见性变更仍需项目所有者确认。

## 3. 测试完整性

完整测试门（full/private）：

- [workspace-ci.yml](../../.github/workflows/workspace-ci.yml)：Linux + macOS，
  同时构建 native 与 full；无 token 时 full 为 54 providers（不含 PDG/PDZ），
  运行 full CTest 与排除 `pdg`/`pdz` 的 conformance；有 token 时追加
  55-provider PDG/PDZ 专项与完整 conformance。
- 每个包仓库有独立 `ci.yml`：匿名拉取 public 依赖；有 token 时拉取 pdg。
- `quirewise-pdg` 额外执行 `ctest -L pdg`。

当前本地证据：

| 测试 | 结果 |
|---|---|
| full CTest | **101/101 passed** |
| native CTest | **53/53 passed** |
| full-public CTest（54 providers） | **93/93 passed** |
| page CTest | **41/41 passed** |
| pdg CTest | **7/7 passed** |
| pdg 全量本地 CTest | **49/49 passed** |
| conformance | **109/109 cases，5,047 checks** |
| public conformance（排除 pdg/pdz） | **105/105 cases** |
| full release verify | passed（55 providers） |

PDG/PDZ 测试只在私有仓库/私有 CI 运行，不能为了公开而删除测试。
当前 15 个 public 包、workspace（native + full-public）与 dist native CI 已全绿；
55-provider 的私有 PDG 门仍需 `WORKSPACE_TOKEN`，见
[V0.7_CI.md](../../reports/V0.7_CI.md)。

## 4. 上传审批

`tools/publish_github.py` 默认只打印计划，不创建仓库、不 push。真正执行需要：

```powershell
$env:QUIREWISE_UPLOAD_APPROVED = "1"
python tools/publish_github.py --owner <owner> --execute
```

脚本默认仍不创建仓库、不 push；上传/公开必须得到项目所有者当次确认。

## 5. 已上传状态

2026-11-29 已在 Quirewise organization 下完成：

- 删除原有 20 个仓库（含旧的 Quirewise、external-consumer-template）；
- 创建并推送 18 个仓库，随后除 `quirewise-pdg` 外转为 public；
- 每个仓库只有 main 分支和 1 个提交，作者为 Hellohistory；
- quirewise-pdg 仍是私有，公开边界不变；
- 本地与远端提交哈希一致。

CI 还需要在组织/仓库级添加 WORKSPACE_TOKEN（fine-grained PAT，
Contents: read），否则各包的依赖 checkout 会失败。

## 6. 历史重写

2026-11-28 已把 18 个仓库全部重写为 **单个 `main` 提交**：

- 旧历史包含 legacy/bridge/vendor/PDG 吸收过程与占位邮箱；
- 新历史只保留当前源码快照，作者为
  `Hellohistory <85825011+Hellohistory@users.noreply.github.com>`；
- 旧历史备份在本机 `F:\Code\06_Toolbox\Quirewise-history-backup\`，不随
  GitHub 上传；
- 重写后已重建 native/full 产物并重跑 96/96 CTest、109/109 conformance。


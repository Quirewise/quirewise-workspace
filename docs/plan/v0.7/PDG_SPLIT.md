# PDG/PDZ 私有包拆分

> 日期：2026-11-28
> 结论：PDG/PDZ 从 `quirewise-page` 拆出为独立私有仓库 `quirewise-pdg`，
> 该包只依赖 `Quirewise::Page`。

## 1. 包边界

| 包 | 内容 |
|---|---|
| `quirewise-page` | DjVu/UVZ/CAJ/CEB、comic、通用 Fixed-page helper |
| `quirewise-pdg` | PDG 单页/目录书、PDZ 容器、PDG/PDZ crypto、全部 PDG/PDZ fixtures 与测试 |

`quirewise-pdg` 的 CMake 依赖只有：

```cmake
target_link_libraries(quirewise_pdg
    PUBLIC $<BUILD_INTERFACE:Quirewise::Page>)
```

Page 公开暴露 Core/Base/Image，并安装
`include/quirewise/page/internal/page.h`（通用页面构建 helper），因此 PDG
不需要直接链接 Archive/Image/Base，也不复刻 page 的公共逻辑。

## 2. 迁移清单

从 page 迁出：

- `src/v03/pdg/**`（PDG/PDZ reader、decoder、crypto、render、PDZ PDF）；
- `src/pdz_reader.c`；
- `include/quirewise/page/internal/{pdg,pdz,pdz_pdf}.h`
  → `include/quirewise/pdg/{pdg,pdz,pdz_pdf,provider}.h`；
- PDG/PDZ tests：fax、parallel、fuzz、PDZ geometry/image/member、
  DJVU unsupported、provider integration；
- fixtures：`sample.pdg`、`pdz-*.pdz`、`book/000*.pdg`；
- `tools/make_pdz_fixtures.py`。

从 base 迁出：

- `pdg_des_tables.c`、`pdg_deslike.c`、PDG TEA128；
- PDG crypto 类型与 `qwbase_crypto_pdg_*` API 删除；
- PDG 专用测试从 base 移出。

Page 保留：

- 通用页面构建 helper（`qw_page_add_image_page`、media type、nested PDF）；
- DjVu/UVZ/CAJ/CEB/comic。

## 3. Provider 变化

拆分前：

```text
page provider = djvu, uvz, pdg, ceb, caj, pdz
```

拆分后：

```text
page provider = djvu, uvz, ceb, caj
pdg  provider = pdg, pdz
```

因此 full provider 数从 **54 → 55**，format id 仍为 **111**，write target
仍为 **35**。

## 4. 验证

| 项 | 结果 |
|---|---|
| page CTest | 41/41 |
| pdg CTest | 7/7（`ctest -L pdg`） |
| pdg 全量本地 CTest | 49/49（含依赖包测试） |
| full CLI providers | 55 |
| conformance | 109/109 cases，5,047 checks |
| full release verify | 通过（CLI/C SDK/Python/Zig） |

## 5. 公开边界

`quirewise-pdg` 保持 **private**。公开任何仓库前仍需：

- 确认 PDG/PDZ 版权；
- `quirewise-conformance` 已 public，但仍含 `corpus/ci/page/*.pdg|.pdz` 和
  `corpus/damaged/page/*.pdz`，需脱敏或移入私有 PDG 仓库；
- 公开仓库历史中不包含 PDG/PDZ 代码或夹具；
- 由项目所有者批准可见性变更。

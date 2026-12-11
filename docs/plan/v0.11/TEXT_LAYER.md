# 文本层 API（R5）

状态：v0.11 已实现并验证。本文固定 `quirewise-pdf-view` 文本层的语义，供上层
（渲染器、选择/搜索、无障碍导出）依赖。

## 1. 结构

```c
typedef struct QwPdfViewRun {
    QwPdfViewBox bbox;        /* 默认用户空间，轴对齐包络 */
    const char *text;         /* UTF-8；纯几何 run 为 NULL */
    const char *font_name;
    double font_size;
    uint32_t color;           /* 0xAARRGGBB，0 = 默认黑 */
    size_t line_id;           /* 同一视觉行共享 */
    int is_image;
    /* 文本布局（文本 run） */
    double origin_x, origin_y;
    double tm_a, tm_b, tm_c, tm_d;
    /* 图像占位字段略 */
} QwPdfViewRun;

typedef struct QwPdfViewCharQuad {
    QwPdfViewBox bbox;        /* 四角的轴对齐包络 */
    size_t line_id;
    uint32_t code;            /* 源字符码（UTF-8 解码）；未知为 0 */
    QwPdfViewPoint corners[4];/* 原点、基线推进、推进+上方向、上方向 */
} QwPdfViewCharQuad;
```

`qw_pdf_view_page_text()` 返回一页的全部 run；`qw_pdf_view_page_char_quads()`
返回逐字符四边形。

## 2. 不变量

1. **坐标**：默认用户空间（点），y 向上，未应用 `/UserUnit`、页面旋转或 CTM。
2. **行分组**：
   - 有 text-space 矩阵时，按“上方向”投影聚类（`|tm_b| > |tm_a|` 视为竖排）；
   - 否则回退到 bbox 长宽判断；
   - 竖排按 x 中心、横排按 y 中心，容差为半个 bbox 尺寸（最小 2pt）。
3. **行内顺序**：同一 `line_id` 内的文本 run 按基线方向投影升序排列；图像
   占位 run 保持原槽位。
4. **字符 quad**：
   - `code` 来自文本 run 的 UTF-8 序列，按字体 advance 逐字符推进；
   - `corners` 跟随基线方向与上方向，旋转文本得到真正的四边形；
   - `bbox` 只由四个角求包络；
   - 若一页完全没有可拆分的文本 run，则回退为“文本层 run 的 bbox”，
     此时 `code = 0`（见限制）。

## 3. 示例

横排 `AB`（`Tm` 单位矩阵，字号 12，原点 `(22, 40)`）：

```text
corners[0] = (22, 40)
corners[1] = (22+advance_A, 40)
corners[2] = 同上 + (0, height)
corners[3] = (22, 40+height)
code       = 'A' (65)
```

旋转 90°（`0 1 -1 0 20 10 Tm`，内容 AB）：

```text
corners[0] ≈ (20, 10)
corners[1] ≈ (20, 10+advance_A)   /* 基线向上 */
corners[2..3] += up 方向（-1, 0）× 字高
code       = 'A'
```

`text-rotated-order.pdf` 进一步验证：内容流先写 CD（y=40）再写 AB（y=10），
文本层输出顺序为 AB、CD（同一 line_id，按基线投影排序）。

## 4. 限制

- 所有坐标均为**轴对齐包络 + 四角**；不提供字形轮廓、字重、斜体标记；
- 回退路径（整页只有光栅化文本 run）的 `code` 为 0，且 quad 为单位置区域；
- 行分组不处理双向文本（RTL）的复杂排版，仅按几何方向聚类；
- 同一字符若被拆成多个 run（多内容流段），按 run 独立处理，不做跨 run 合并。

## 5. 验证夹具

| 夹具 | 断言 |
|---|---|
| `text-lines.pdf` | 横排两行 AB/CD，4 个 quad，code A–D，line_id 分离 |
| `text-rotated.pdf` | 旋转 90°，code A/B，基线竖直 |
| `text-rotated-lines.pdf` | 两条平行旋转行获得不同 line_id |
| `text-rotated-order.pdf` | 同一旋转行内按基线投影排序 |

相关测试：`libraries/quirewise-pdf-view/tests/pdf_view_test.c`
（`test_text_line_ids`、`test_char_quads`、`test_rotated_char_quads`、
`test_rotated_line_ids`、`test_rotated_run_order`）。


## 示例代码

### C（`libraries/quirewise-pdf-view/examples/text_layer.c`）

构建树内：

```bash
cmake --build <build> --target quirewise_text_layer_example
./quirewise_text_layer_example tests/data/pdf/text-lines.pdf
```

示例打印每页的 run（`line_id`、文本、基线）与字符 quad 数量，并断言
bbox 有序、`line_id` 非递减、quad 角点有限且非空；CTest 中注册为
`quirewise_text_layer_example`。

### Python（`quirewise` wheel）

```python
import quirewise

with quirewise.open_pdf("tests/data/pdf/text-lines.pdf") as pdf:
    runs = pdf.page_text(0)          # JSON snapshot decoded to dicts
    for run in runs:
        print(run["line_id"], run.get("text"), run["bbox"])
    assert all(runs[i]["line_id"] <= runs[i + 1]["line_id"]
               for i in range(len(runs) - 1))
```

`page_text()` 返回与 C 结构同名的字段（`bbox`、`text`、`line_id`、
`font_size`、`origin_x/y` 等），二进制占位图不进入该列表。

## 已修复问题（第 111 轮记录，第 112 轮修复）

在 `text-lines.pdf` 上按“先 `page_text`、后 `page_char_quads`”的顺序调用，
示例进程出现 `0xC0000005` 访问冲突；仅调用 `page_text` 则正常。需下一轮
用最小复现隔离（怀疑两次快照共享预算记账或 char-quad 过滤路径）。

**根因**：`pdf_text.c` 的 `font_cache` 把 `QwPdfFont`（含资源名）分配在
调用方的 arena 里，而 `qw_pdf_view_page_text` 每次用临时 arena 并在返回前
销毁它，缓存却留在 document 上。第二次提取沿缓存链读取已释放内存，
触发 `0xC0000005`。修复：`qw_pdf_clear_font_cache()` 在销毁临时 arena
前清空缓存；新增“连续两次 page_text + quads after text”回归测试。

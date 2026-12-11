# 性能基线（2026-12-12，第 125 轮）

## 1. 方法

- 环境：Windows x64，MinGW gcc 15.2，`-O3` 包构建；`cc` 完整构建的 CLI；
- 每次命令取 **5 次中位数**，含进程启动开销；
- 语料：
  - `text-lines.pdf`（小文本页，2.0 MB）；
  - `big.pdf`（由 1200 段文本转换而来，3.5 MB，文本→PDF 路径）；
- 命令：
  - `quirewise read <pdf> --metadata`
  - `quirewise read <pdf> --text -o out.txt --overwrite`
  - `pdfrenderdump <pdf>`（构建显示列表并 dump）
  - `pdfrasterdump <pdf>`（首页光栅化）

复现：

```bash
python docs/plan/v0.11/perf/make_data.py --cli <build>/quirewise-cli/quirewise.exe --out .tmp/perf-data
python docs/plan/v0.11/perf/bench.py \
  --cli <build>/quirewise-cli/quirewise.exe \
  --render <build>/quirewise-pdf-render/pdfrenderdump.exe \
  --raster <build>/quirewise-pdf-raster/pdfrasterdump.exe \
  --data .tmp/perf-data --runs 5
```

## 2. 结果（毫秒，中位数）

| 夹具 | 大小 | read_metadata | read_text | render_list | raster_page |
|---|---|---|---|---|---|
| text-lines.pdf | 2.0 MB | 58.1 | 76.2 | 15.4 | 15.7 |
| big.pdf | 3.5 MB | 75.8 | **23,224** | 207.8 | 67.9 |

## 3. 观察

1. **文本提取是热点**：`big.pdf` 的 `read --text` 约 **23.2 s**，而元数据只需
   75.8 ms、显示列表 207.8 ms、首页光栅化 67.9 ms。耗时随页数增长明显快于
   线性，疑似**按页重复解析/重复加载字体**（PDF 层文本提取为逐页调用，
   字体缓存或跨页复用可能不足）。
2. 小文档开销主要是进程启动（15–76 ms），可接受。
3. 显示列表与光栅化在 big.pdf 上分别为 207.8 ms / 67.9 ms（首页），
   与文本提取不在一个量级。

## 4. 下一步

1. 对 `read --text` 做一次分页计时（前 1/10/50/100 页），确认是否超线性；
2. 检查 `quirewise-pdf` 文本提取的字体缓存生命周期（是否每页重建）；
3. 若确认为逐页重复解析，考虑在文档级缓存字体/资源；
4. 修复后把 `big.pdf` 的 `read_text` 纳入基线对比。

## 5. 结论

基线已建立：除**大文档文本提取**外，其余路径在数十至数百毫秒量级。
下一轮优先定位 `read_text` 的 23 s 热点。

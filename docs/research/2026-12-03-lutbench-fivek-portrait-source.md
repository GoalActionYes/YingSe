# LUTBench 暖调人像的 FiveK 原片已取回

论文图 1 的双人照已定位到 FiveK 的第 0764 张，原始 DNG 已完整取回。官方缩略图和 DNG 内嵌预览分别与论文输入格对齐。下一次可以直接用这张原片重建输入转换，但仍缺 S024 色表及其精确输入转换，或作者的原尺寸标准前后成片。已有的肤色改善和浅色高光退化仍以论文缩图试验为准。 [论文图 1](https://arxiv.org/html/2611.23113v1) · [前一轮真实成片](2026-12-02-lutbench-shared-look-coverage.md) · [FiveK 官方目录](https://data.csail.mit.edu/graphics/fivek/)

## 为什么补原片

前一轮在双人照上扩大同款调色的参考范围，左右脸颊误差降至 2.20 RGB8，浅色高光误差却从 5.12 增为 8.65。当时只有 236×117 的论文裁片。已用开发缓存中的 1,158 张照片只定位到织物和山水，未取得双人照。两张找到的缓存与论文输入的显影亮度也不同。本轮问题是能否从官方资料取回实际双人原片，并核对能否直接取得完整标准成片。计算只做灰度配准，无训练。 [缩放与缓存核验](2026-12-02-highlight-resize-order.md)

## 取件和核验

1. 下载 FiveK 官方 HTML 索引、两份研究许可及对应名单。索引共 5,000 张，查其中全部 1,341 张标为 `person(s)` 的 Expert C 缩略图，不扫其他类别。缩略图总量 34,272,368 字节，使用 6 并发，单文件最多 128 KiB，总预算 96 MiB。许可证限制非商业研究。文件仅在本机课程研究目录中使用。
2. 沿用之前的阈值，至少 12 个仿射内点，且内点在查询图横纵坐标的跨度分别至少为 25%。双人原格与同图暖调格有 441 个内点，其他四行暖调格均为 0。两次人物缩略图检查都只找到一个达到门槛的目录条目 `a0764-MB_070908_088`。其 159 个内点的横纵跨度分别为 94.65% 和 89.51%，中位残差为 0.174 个缩略图像素。下一名只有 4 个内点。
3. 官方索引将此条目直接连到同名 DNG。按 `filesAdobe.txt` 的研究许可取回 12,115,782 字节。首个请求超时后，核对原始长度、ETag 和返回的字节区间，再续传剩余部分。ExifTool 读取 DNG 1.2、4476×2954 的原始图尺寸和 256×171 的嵌入预览，对元数据报告了非标准 XMP 标签等警告。嵌入预览与论文原格有 309 个仿射内点。近编号 `087` 和 `090` 的缩略图均为 0 内点。目视可对应两人的轮廓、眼镜和背景。31 个共享 `MB_070908` 源文件前缀的条目在后续拆分中保守视为同一来源组。 [官方原片条目](https://data.csail.mit.edu/graphics/fivek/#0764) · [FiveK 许可](https://data.csail.mit.edu/graphics/fivek/legal/LicenseAdobe.txt)

LUTBench 作者在 12 月 1 日更新了公开仓库。固定版本 `7fd52f3` 中有项目说明和论文图板，尚无 S024 文件、精确转换参数或单张可用的完整目标图。论文说明标准转换包含编码曲线、RGB 原色和曝光偏移。FiveK 下的五位专家成片为另一套独立编辑。不能用缓存的显影版本、论文裁片或 FiveK 专家成片替代 S024 的原尺寸真值。 [LUTBench 固定发布说明](https://github.com/LouckXu/LUTBench/tree/7fd52f30c1ae7709551d00bc8368a5b50ab) · [作者输入转换说明](https://arxiv.org/html/2611.23113v1#S3.SS3)

## 复现

从官方目录准备 Index 文件（本机名为 `index`）、`LicenseAdobe.txt`、`LicenseAdobeMIT.txt`、`filesAdobe.txt` 和 `filesAdobeMIT.txt`。继续沿用[论文图板核验](2026-12-02-highlight-resize-order.md)中的环境，用下面路径在仓库根目录运行。同一缓存的第二次运行省略 `--download`，并指定另一个新目录。首次取件与查找合计约 351 秒，纯本机复核约 33 秒。两遍报告逐字节一致。本机环境使用 Pillow 12.1.1、OpenCV 4.11.0、NumPy 2.5.4。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$source="$base/lutbench-fivek-source-20261203-a"
$figure="$base/lutbench-published-portrait-source-a/teaser.png"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/audit_lutbench_fivek_portrait.py $figure $source "$source/new-check" --download
~~~

| 证据 | SHA-256 |
| --- | --- |
| FiveK 官方索引 | `cc11c048a6c29459628cd0989ba28324857988eac10894773b8a20dbb9fd3127` |
| 缩略图缓存指纹 | `c253ca94b82c51a5f3e445cdb17541ae07f1d6c05333ef8349e32e7a080e4264` |
| 两次扫描报告 | `f792c61a4346764baad37d0e5e814f7764fa03d45f7f089e3edf97e73500abb9` |
| 完整原片 | `54412c17c8f61aa1a977cea17fb72e1525e2bc54770ce4e2b1ac903d6b1c9a33` |
| ExifTool 提取的 `ThumbnailTIFF` | `ecae669e6d071be79e494fbf5f72012a73c028838f5d3ea345694a746ac65c00` |

缓存指纹按文件名排序，顺序汇入 UTF-8 文件名、零字节和原始 JPEG 的 32 字节 SHA-256。EGM 独立复核了索引链接、匹配口径和两份扫描结果。根据复核补查了完整 DNG 的嵌入预览和近编号负例。原片、官方索引、许可、图像和完整回执保留本机。

## 下一步

这张照片已经用于开发，不能计入独立验收。取得 S024 原始转换和色表或原尺寸标准前后图后，再固定同一原片检查高光退化，继续按此前的肤色、浅色区及整图门槛判断。现有公开内容只能支撑原片核验。稳定版 1.3 继续用于课程交付，跨场景彩色候选仍待通过开发、独立图片、人评和视频验收。

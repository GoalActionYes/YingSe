# 双人照的浅色偏差未由本次显影高光曲线解释

为复查 LUTBench 人像的浅色高光退化，用同一份 FiveK 0764 DNG 重建论文图 1 的未调色输入。固定其他条件，仅比较压缩高光和超出显示范围时直接截白。对齐后两幅输出只差 6 个像素。原试验 1,988 个有效浅色像素全部一致。两臂相对论文原格的浅色区误差均为 3.487 RGB8，高于事前 3 RGB8 门槛。结束把这条曲线作为该照片基底差异的解释。 [原片核验](2026-12-03-lutbench-fivek-portrait-source.md) · [事前协议](../../experimental/adaptive-reference-20261113/lutbench-neutral-render-protocol.md) · [本机对照图](../../outputs/adaptive-reference-20261113/lutbench-neutral-render-a/compare.png)

## 实际对照

论文附录 A1 给出通用照片显影流程。复用 RawPy 0.28.0／LibRaw 0.22.2，使用相机白平衡、半尺寸解码、16 位线性 sRGB、关闭自动提亮、亮度乘数 1/16 和高光混合模式 2。把解码值按 16 倍还原后在浮点线性域缩至 384×256。论文未给缩放插值器，本轮固定为面积重采样。两臂在同一线性输入上分别处理超过 0.75 的值，或保留原值到 1 再截白。随后同样做 sRGB 编码、写出 16 位 PNG。重建工作图保留完整画幅，对论文格内比较使用一份固定仿射对齐。 [论文显影及色表转换说明](https://arxiv.org/html/2611.23113v1#A1)

对齐使用压缩臂建立几何关系，两臂复用。277 个内点在格内横向和纵向跨度分别为 96.2% 和 88.4%，格内 27,612 个像素均有源图支持。以论文原格固定原试验的整图、浅色、左右脸颊测区。单位为 RGB8 码值的平均绝对误差。

| 区域 | 像素 | 压缩臂相对原格 | 截白臂相对原格 | 两臂差异 |
| --- | ---: | ---: | ---: | ---: |
| 整图 | 27,612 | 2.56145 | 2.56141 | 0.00008 |
| 浅色区 | 1,988 | 3.48675 | 3.48675 | 0 |
| 左脸颊 | 242 | 1.55234 | 1.55234 | 0 |
| 右脸颊 | 244 | 1.83197 | 1.83197 | 0 |

缩至 384 像素后，解码线性值的最大通道值只有 0.7922。截白阈值 1 在此图没有触发。以最近邻映射测量曲线作用掩膜，整图 0.0326% 的像素达到压缩起点，浅色区及脸颊测区均为 0。两臂的数值变化集中在少量极亮像素。两种成片相对论文原格仍有可见的明暗、细节和颜色差异，现有证据未分离 LibRaw 版本、缩放插值、对齐以及论文图板自身处理的影响。

## 对软件下一步的影响

这个重建把原片恢复到论文所公开的 384 像素工作流程，浅色区精度仍不足以把它当成论文原格的精确替代。早期多参考拟合的浅色区退化为 3.53 RGB8，本轮仅测到输入显影高光曲线的影响。其结果不能归因该退化，也不能外推到更亮照片。标准工作图与原始 RAW 尺寸不同。当前公开资料仍没有 S024 的色表、对应的精确输入转换或标准前后成片。将来可用它们直接检查已观察到的浅色过调。按论文需要时仍应区分显影曲线和色表之前的编码、曝光、原色转换。 [多参考拟合失败例](2026-12-02-lutbench-shared-look-coverage.md) · [作者发布页](https://github.com/LouckXu/LUTBench/tree/7fd52f30c1ae7709551d00bc8368a5b50ab)

## 复现

沿用[本地照片定位](2026-12-02-highlight-resize-order.md)中的研究 Python 环境和 [SyncLight 的隔离 RAW 解码器](2026-11-18-synclight-real-pixel.md)。以下命令在仓库根目录运行。复核时给第二次运行指定另一个新目录。原片、论文图板、环境和出图保留本机。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$decoder="$base/synclight-real-pixel-input/decoder"
$raw="$base/lutbench-fivek-source-20261203-a/a0764-MB_070908_088.dng"
$figure="$base/lutbench-published-portrait-source-a/teaser.png"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_lutbench_neutral_render.py $raw $decoder $figure "$base/lutbench-neutral-render-new"
~~~

两次运行用时 7.24 和 6.94 秒，23 个输出文件逐字节一致。另从保存的 PNG 和掩膜独立复算四个区域，核对两张工作图可解码为 16 位 RGB，结果报告 SHA-256 为 `496df0ecce727b35f703a359cccf5b5876eb51a908edf7265fb2f3161b3bf16f`。本轮无训练、软件候选或独立验收。

# Pixel Cube 实拍出版图新增偏青反例，未补足训练配对

从论文图 11 和图 12 的 Input 与 Ground Truth 两列取出 6 对实拍图。两位重复出现在图 12 的人物分别沿用图 11 的来源身份。两套出版文件对应的 12 个图像对象逐像素相同。6 对中有 2 对通过面部、双眼和双颊邻域的原位检查，均为同一位人物。实拍正反方向与冷、暖编辑对照共 24 项，双颊同时满足方向、幅度、有效覆盖和配准的数量为 0。[事前协议](../../experimental/adaptive-reference-20261113/pixel-cube-publication-protocol.md) · [数值及哈希](2026-12-04-pixel-cube-publication-evidence.json)

## 公开图与相机文件的差别

作者记录了同步相机与 LED 环境光的轮换拍摄，并用同一段人物动作取得不同灯光及平光图。本轮读取的是论文排版中独立的实拍图像对象，避开了示意球和各模型的输出。两套出版 PDF 的对象均为无嵌入 ICC 的 CMYK，统一按 Pillow 转为 RGB 再以 256 像素边长分析。这个颜色表示可以验证映色处理普通出版图时的行为，但不能用于定量推断相机颜色、曝光或准确灯色。图 12 的浅色或白色背景也不能当作原始灯下的白墙真值。[论文第 4.1、6.1 节与图 11、12](https://ivlab.cs.gmu.edu/files/SIGGRAPH2026_PixelCube_hi.pdf) · [本机测区](../../outputs/adaptive-reference-20261113/pixel-cube-publication-a/registered-regions.png)

项目页的 Data 链接实际打开题为「PixelCube Dataset Access Request」的表单。此次取到的是公开的 CC BY 4.0 论文，整套视频、原始相机记录及其授权范围需按作者的申请入口核实。当前没有将这 6 对图用于训练或作为独立验收素材。[作者项目页](https://yufanzhang82.github.io/PixelCube/)

## 实际工作台出片

在 13 号中用图 12 的两组实拍及各自固定暖调开关作为参考，用同一张已有室内人像作目标。8 张成片和 1 张同图由正常上传、分析和 PNG 导出完成。评分预期为关闭时保持目标原色，开启时以同一色表处理目标。两个组均未完整达标。

| 案例与区域 | 未编辑参考相对目标原色误差 | 从同一参考加暖传来的风格增量 |
| --- | ---: | ---: |
| 图 12 第 1 行，偏暖室内参考，目标右白幕 | 18.20 RGB8 | 152.0% |
| 图 12 第 2 行，偏青参考，目标左脸颊 | 22.10 RGB8 | −15.5% |
| 图 12 第 2 行，改用同人物平光参考，目标左脸颊 | 18.34 RGB8 | 40.6% |

图 12 第 2 行关闭时已把目标脸和白幕染青，打开暖调后仍明显偏青。负投影表示实际颜色变化在预期方向上的分量为负。改用平光出版图后能传出一部分暖意，肤色偏差仍超出既有 3 RGB8 门槛。并排图中的预期成片是离线对照。此案例用于回归误染和漏迁移，普通两图算法及产品验收范围保持既定目标。[本机图 12 第 1 行成片](../../outputs/adaptive-reference-20261113/pixel-cube-publication-a/f12-1-comparison.png) · [本机图 12 第 2 行成片](../../outputs/adaptive-reference-20261113/pixel-cube-publication-a/f12-2-comparison.png)

## 复现

在实拍回归的研究环境中追加 Codex 本机捆绑 Python 的 `Lib/site-packages` 到 `PYTHONPATH`，供 `pypdf` 读取 PDF 对象。把公开期刊版和 arXiv 文件分别放为 `paper.pdf`、`preprint.pdf`，脚本校验两个哈希。已下载文件分别为 48,542,482 和 48,317,008 字节。正反序生成的 21 张 PNG 逐文件一致，另从各自实际导出像素独立复算表中前两行，同图保持原像素。原始 PDF、纸面图和成片保留本机。[期刊 PDF](https://ivlab.cs.gmu.edu/files/SIGGRAPH2026_PixelCube_hi.pdf) · [预印本](https://arxiv.org/pdf/2606.02919) · [研究环境](2026-12-04-real-reference-regression.md#怎么复现)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$source="$base/pixel-cube-publication-20261204"
$script='experimental/adaptive-reference-20261113/probe_pixel_cube_publication.py'
$py='.tools/adaptive-env/Scripts/python.exe'
& $py $script $base $source "$base/pixel-cube-publication-check-a"
& $py $script $base $source "$base/pixel-cube-publication-check-b" --reverse
~~~

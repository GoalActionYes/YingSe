# 场景线性估计保留参考明暗后，已有冷暖风格仍会丢失或反向

固定 SamsungLabs 以场景线性 XYZ 为监督的公开权重，比较两种输出。完整估计同时改明暗与色彩，另一种只借估计的色彩比例，保留参考原有线性亮度，再用相同的颜色重放出片。实拍人像和白墙的完整目标组仍为 **0／10**。保留参考明暗能减少完整估计造成的部分底色偏差，实际风格响应仍不足，有些位置还反向。 [事前协议](../../experimental/adaptive-reference-20261113/scene-linear-reference-chroma-protocol.md) · [上游线性化原理](https://arxiv.org/html/2512.08564v4#A11.SS11)

## 样片能看见的变化

Gros 第 3 包暖灯参考第 4 包冷灯时，右脸颊在未编辑参考下的偏差，从完整估计的 39.45 降到保留明暗的 12.48 RGB8，13 号为 26.76。完整估计的有意暖、冷变化分别约为原预期的 216% 和 364%。保留参考明暗后，两者分别为 −7% 和 −269%，与所需的方向相反。该例的整图未编辑偏差也从 22.55 降到 7.09 RGB8。保色改善不能补偿风格方向错误。

MIT 复印室右墙在未编辑参考下，13 号误差为 44.63，完整估计为 46.75，保留明暗后为 13.31 RGB8。暖调由完整估计的 155% 变为 −19%，冷调仍过强，为 210%。原标准继续要求区域误差至多 3 RGB8，风格幅度为 75%–125%。 [人像对照](../../outputs/adaptive-reference-20261113/scene-linear-reference-chroma-20261205-a/gros-compare.png) · [白墙对照](../../outputs/adaptive-reference-20261113/scene-linear-reference-chroma-20261205-a/mit-compare.png)

| 来源 | 未编辑参考估计底色误差，完整 → 保留明暗 | 估计底色随有意风格漂移中位数，完整 → 保留明暗 | 实际成片的风格方向反向，完整 → 保留明暗 |
| --- | ---: | ---: | ---: |
| Gros | 60.55 → 7.03 RGB8 | 69.3% → 103.7% | 48／132 → 70／132 |
| MIT | 24.97 → 4.08 RGB8 | 63.6% → 91.1% | 21／70 → 23／70 |

保留明暗这一条件实际生效。解码落盘 PNG 后，参考和估计底色的线性亮度平均差在两个来源分别降至 0.00144、0.00039（以 1 为范围上限）。即使底色误差明显下降，底色仍吸收了更多应由程序传过去的后期编辑。两臂的全部 120 张普通跨场景结果都通过各自参考内部的颜色拟合门槛并进入重放。参考拟合能做成功，不足以确认其估计的拍摄底色，或确认目标上的风格方向。结束使用当前冻结的线性化模型与原三次重放组合。

两组的参考原图、测区和已知编辑只用于评分。同图原样返回。研究脚本读取普通 RGB 参考及目标，未用这些开发照片训练。该试验没有使用正式独立评估素材或真人评分，也没有运行视频。

## 文件身份与计算范围

上游固定为 `5a845f673edfdf92de18dcfc20d204f79f1ba38b`。只取得线性化实现、权重和许可，共 2,811,996 字节。以 Git blob 检查三个原件，严格加载 PyTorch 权重。模型输入保留上游的 0.85 缩放，线性估计用 0.7 增益，随后转换至 sRGB。用于保留明暗的分支在编码和裁切前保持线性亮度。上游许可为 CC BY-NC-SA 4.0，适用于本机非商业课程研究，本项目未打包其代码或权重。 [上游线性化代码](https://github.com/SamsungLabs/modular_neural_isp/blob/5a845f673edfdf92de18dcfc20d204f79f1ba38b/io_/linearization.py) · [上游许可](https://github.com/SamsungLabs/modular_neural_isp/blob/5a845f673edfdf92de18dcfc20d204f79f1ba38b/LICENSE.md)

首次正序在两组出片、落盘和评分后超出 8 分钟，未写总报告。保留首遍的完整成片和输出回执，从已落盘像素恢复原评分。为反序复验，将每份参考多目标重复使用的拟合提取出来，依据相同参考、方法与文件哈希复用同一映射。统一使用原拟合、留块检查和强度，目标仍各自渲染。

反序完整运行 432.89 秒，含估计、拟合、出片和评分。与首次正序保留的 200 张 PNG 及恢复后的三份运行记录逐字节一致。另从实际成片复算 30 项未编辑整图误差和登记案例的 24 项区内读数。4 项评分测试通过。 [数值和文件指纹](2026-12-05-scene-linear-reference-chroma-evidence.json)

## 复现

从仓库根运行。将上游三份原件放到独立本机目录，其文件名和 Git blob 指纹见脚本。复用现有开发环境、基线和实拍归档。反序使用新输出目录。

~~~powershell
$r = 'experimental/adaptive-reference-20261113'
$b = 'outputs/adaptive-reference-20261113'
$source = "$b/modular-neural-isp-5a845f6"
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '4'
$env:CUBLAS_WORKSPACE_CONFIG = ':4096:8'
$py = './.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_scene_linear_reference_chroma.py" $b $source "$b/scene-linear-reference-chroma-repro-a"
& $py -X utf8 "$r/probe_scene_linear_reference_chroma.py" $b $source "$b/scene-linear-reference-chroma-repro-b" --reverse
& $py -X utf8 -m unittest discover -s $r -p 'test_warmth_development_workbench.py'
~~~

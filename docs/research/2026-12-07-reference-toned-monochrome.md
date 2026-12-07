# 参考单色调的识别与高光保护

让参考中缺少数据的高光范围逐渐回到白点后，受控棕褐成片的整图误差从 1.312 降至 0.126 RGB8，新增饱和从 4.477% 降至零。完整的作者棕褐参考能通过识别，但同一作者图的两处裁切都未通过。暂不接入课程版。 [本机人像成片](../../outputs/adaptive-reference-20261113/reference-toned-monochrome-20261207-taper-a/comparison.png) · [真实作者区域对照](../../outputs/adaptive-reference-20261113/reference-toned-monochrome-20261207-author-holdout-a/comparison.png)

## 做了什么

课程版在明确的纯灰度参考上支持完整黑白迁移。带棕褐色或蓝色的黑白风格仍走普通彩色处理，可能留下目标原肤色。这次检验，参考图里同明度的地方是否足够接近同一颜色，能否据此识别并重现有意单色调，同时拒绝现场灯色和普通全彩暖调。按 BT.709 编码明度在交错分块之间拟合和验证，任一象限第 95 百分位误差超过 3 RGB8 即拒绝。通过识别则重放单色曲线并混合到 80%，拒绝时沿用旧 13 号成片。 [事前协议](../../experimental/adaptive-reference-20261113/reference-toned-monochrome-protocol.md) · [纯灰度入口](2026-12-01-portrait-monochrome-endpoint.md)

作者的 JPEG 是彩色、灰度、棕褐的三联图。首次运行将整张错当成棕褐参考，拒绝只说明混合拼版未准入。发现后按原图三个等高画幅固定取底部，单独的真实棕褐画面通过，两折各象限误差为 2／2／2／3 RGB8。整张拼版作为负例保留，五档现场灯光与青光、全彩加暖也全部拒绝。 [George Shuklin 的原图，CC BY-SA 1.0](https://commons.wikimedia.org/wiki/File:Sepia_sample.jpg) · [实拍灯光来源](2026-12-07-gros-video-light.md)

## 受控成片与高光

| 参考 | 13 号整图误差 | 原拟合整图误差 | 高光收敛后整图误差 | 新增端点像素 |
| --- | ---: | ---: | ---: | ---: |
| 受控冷蓝 | 23.445 | 0.008 | 0.008 | 均为零 |
| 受控棕褐 | 15.961 | 1.312 | 0.126 | 4.477% → 0% |

误差单位为 RGB8，与目标应用已知配方的 80% 期望图比较。原棕褐参考曲线最高有数据的明度为 204，目标 45.20% 的像素高于这个值。原拟合把明度 204 的色差用于更亮处，导致 31,358 个像素新增高端通道饱和，均处于参考未覆盖的区间。让色差线性降至明度 255 时为零后，两个受控方向都通过原有的逐区误差、风格幅度和端点限制。作者完整棕褐参考在真人目标新增端点约 0.002%，低于 1% 限制。该真人没有作者期望图，只能核对准入与端点。 [逐区数值和成片哈希](2026-12-07-reference-toned-monochrome-evidence.json)

## 用真实编辑做区域留出

从作者同一张彩色画面的左、右两处取目标，用棕褐成片的另一处作参考。目标区域的作者棕褐成片只用于离线测量。两个参考裁切的最差验证误差分别为 4 和 5 RGB8，均超过 3 的事前门槛，软件按规则回到 13 号结果。两侧整图误差为 9.12、13.54 RGB8。这个结果说明完整参考能识别仍不足以保证裁切后可靠。真实留出未通过，现有证据只支持「限制高光外推可以减少受控样片退化」。普通跨场景彩色人像的青偏、独立画质和视频验收仍待解决。 [区域留出事前协议](../../experimental/adaptive-reference-20261113/reference-toned-monochrome-author-holdout-protocol.md) · [普通彩色的剪映对照](2026-12-07-current-course-vs-jianying.md)

## 复现

高光修正正反序 9.67／9.48 秒，47 张 PNG 与数值回执逐字节一致。真实留出正反序 3.34／3.31 秒，11 张 PNG 与回执逐字节一致。另核对八份负例的输出与旧成片完全相同，并从落盘图重算区域误差和端点。纯灰度输入未触发新增判定。原片、生成图和模型保存本机，全部素材已用于开发。

在研究工作树运行，使用已有 Python 和 13 号权重。准备原作者 JPEG 到下列探针固定的目录，复验会检查原件 SHA-256。视频灯光及两组人物素材沿用项目已登记输入。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;$b/reference-signed-parent-source/site;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$python = '.tools/adaptive-env/Scripts/python.exe'
$probe = "$r/probe_reference_toned_monochrome.py"
& $python -X utf8 -u $probe $b "$b/reference-toned-monochrome-$stamp-control"
& $python -X utf8 -u $probe $b "$b/reference-toned-monochrome-$stamp-a" --taper-highlights
& $python -X utf8 -u $probe $b "$b/reference-toned-monochrome-$stamp-b" --taper-highlights --reverse
$holdout = "$r/probe_reference_toned_monochrome_author_holdout.py"
& $python -X utf8 -u $holdout $b "$b/reference-toned-monochrome-$stamp-holdout-a"
& $python -X utf8 -u $holdout $b "$b/reference-toned-monochrome-$stamp-holdout-b" --reverse
~~~

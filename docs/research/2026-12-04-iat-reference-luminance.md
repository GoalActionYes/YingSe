# 学习式曝光校正减轻部分偏色，也反转了作者的压暗

用公开的 IAT 曝光模型生成参考 Y′ 统计，Cb／Cr 仍取原参考。保持 13 号权重、目标画面、默认微调和 80% 强度，用同一工作台实际导出。八个实拍方向均未完整通过，三项原通过检查失守，51 项误差或漂移增加超过 1 RGB8。继续筛查的收益不足，本轮停止直接替换参考亮度的配置。 [事前协议](../../experimental/adaptive-reference-20261113/iat-reference-luminance-protocol.md) · [核验数据](2026-12-04-iat-reference-luminance-evidence.json)

## 改善与退化

| 测量项 | 13 号 | IAT 参考亮度 |
| --- | ---: | ---: |
| UW 第 2 段，未编辑参考对室内人像右白幕的误差 | 78.49 RGB8 | 59.83 RGB8 |
| 同一参考加暖后传到右白幕的风格增量 | 24.4% | 51.5% |
| Fuji 樱花标准参考对人像肤色的误差 | 13.32 RGB8 | 3.21 RGB8 |
| 同一参考切换 Classic Chrome 后传到肤色的风格增量 | 33.1% | 61.3% |
| 香港金属街景开启风格后的浅色区误差 | 14.77 RGB8 | 42.12 RGB8 |

两组人像的偏色减少，风格仍低于 75% 的幅度要求。MIT 改换目标灯档后有一项灰色测区误差下降 28.96 RGB8，香港金属街景仍有明显退化。报告保留各方向的改善与退化。 [Fuji 人像对照](../../outputs/adaptive-reference-20261113/iat-reference-luminance-a/fuji-portrait.png) · [UW 白幕对照](../../outputs/adaptive-reference-20261113/iat-reference-luminance-a/screen-zoom_video2.png)

另用同一真实作者的曝光和 filmic 前后图作为两张参考。它们的意图已核实为压暗，缺少作者给两个新目标的同款成片，因此只检查原有压暗方向有没有丢失。Gros 整图变化由 −8.43 变成 +2.72 RGB8，右脸颊从 −5.79 变为 −0.14。另一人像整图由 −8.00 变为 +0.14，脸颊由 −5.14 变为 +1.58。候选能纠正部分原来的亮度偏差，同时也会把创作中的压暗当成曝光错误。自动估计拍摄曝光时仍需要能区分作者意图的独立证据。 [作者调色身份](2026-12-01-portrait-author-tonal-edits.md) · [两张实际成片](../../outputs/adaptive-reference-20261113/iat-reference-luminance-tonal-a/gros.png)

## 模型与复验

复用作者 GitHub 提交 `c76472265247f47cea57649af28b15018bb64cb1` 的曝光权重。固定版本的源码、权重、示例和 Apache 2.0 许可共 560,156 字节。加载时核对文件哈希、使用 `weights_only=True` 并严格恢复 161 项状态，共 91,154 个参数。兼容层移除未使用的旧导入，替换评估模式下不改变数据的随机深度层及等价的初始化和二元组助手，现有 Python 环境无需增装包。作者示例缩至 256 × 256 后在 GPU 上重复得到相同结果，原尺寸 CPU 预检已停止。实际工作台走原有 GPU 渲染链。权重与示例留本机，只作课程研究对照。 [固定项目源码与说明](https://github.com/cuiziteng/Illumination-Adaptive-Transformer/tree/c76472265247f47cea57649af28b15018bb64cb1) · [曝光权重](https://github.com/cuiziteng/Illumination-Adaptive-Transformer/blob/c76472265247f47cea57649af28b15018bb64cb1/IAT_enhance/best_Epoch_exposure.pth)

两遍的 37 张工作台导出和 10 张对照图合计 47 个 PNG 逐文件同哈希，9 张同图成片逐像素保持目标。单独从落盘文件复算 UW 右白幕的偏差和风格增量，以及作者压暗在 Gros 目标的亮度变化。此轮未训练、未接入默认入口，也未进入独立图片、人评或视频验收。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$py='.tools/adaptive-env/Scripts/python.exe'
$verify='experimental/adaptive-reference-20261113/verify_real_reference_regression.py'
$tonal='experimental/adaptive-reference-20261113/probe_iat_reference_luminance.py'
$factory='probe_iat_reference_luminance:iat_workbench'
& $py $verify $base "$base/iat-reference-luminance-new-a" --factory $factory
& $py $verify $base "$base/iat-reference-luminance-new-b" --factory $factory --reverse
& $py $tonal $base "$base/iat-reference-luminance-tonal-new-a"
& $py $tonal $base "$base/iat-reference-luminance-tonal-new-b" --reverse
~~~

复现使用现有研究环境，并将固定的作者模型文件放在本机 `outputs/adaptive-reference-20261113/iat-official-exposure-20261204`。脚本内登记了文件哈希。 [研究运行环境](2026-12-04-real-reference-regression.md#怎么复现)

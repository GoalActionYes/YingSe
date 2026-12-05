# 线性光强度混合未改善跨场景保色与风格

固定 13 号的成片、80% 强度和手动调整顺序，把混合从 sRGB 编码值移到线性光。正常入口导出后，20 个跨场景组合的完整通过数仍为零。有两项分数通过原线，集中在同一张 Film B 人像的右颊；四项原已达标的测试退化，涉及浅墙和人像白幕。停止将这项固定混合用作画质改进。 [事前协议](../../experimental/adaptive-reference-20261113/linear-light-strength-protocol.md) · [全部分项和文件身份](2026-12-05-linear-light-strength-evidence.json)

| 实际测区 | 13 号 | 线性光混合 |
| --- | ---: | ---: |
| MIT 炉旁左墙，参考只换现场灯、未编辑时的原色误差 | 15.68 RGB8 | 15.87 RGB8 |
| MIT 炉旁左墙，换灯档位下的有意暖调幅度 | 4.48% | 4.27% |
| 无人目标的左墙，冷灯参考开关局部暖肤时的误染 | 2.64 RGB8 | 3.09 RGB8 |
| 真人右白幕，参考换灯后、同样开启暖肤时的变化 | 2.97 RGB8 | 3.39 RGB8 |
| Film B 冷灯右颊的有意风格幅度 | 73.30% | 75.35% |

颜色误差以 RGB8 平均绝对差计。风格百分比是成片变化在已知有意编辑方向上的投影。Film B 的右颊过了幅度线，该组合的其它测区仍未达到联合要求。 [本机 MIT 左墙成片](../../outputs/adaptive-reference-20261113/linear-light-strength-20261205-a/comparison/wall/mit/comparison.png) · [本机 Film B 人像](../../outputs/adaptive-reference-20261113/linear-light-strength-20261205-a/comparison/film/03-from-02/comparison.png)

80 张跨图输出相对于旧版的整图差，中位数为 0.31 RGB8，最强的一张为 3.88 RGB8。在这 80 张的 188,416,512 个 RGB 通道样本中，64,962,942 个变亮，未出现变暗。结果符合在逆 sRGB 传递函数后做混合时的亮度方向。改了强度档位的插值，即使局部风格幅度提高，也不会补足原先的参考颜色判断。此结论限于本轮的混合方式与冻结输入。 [sRGB 与线性光的关系](https://www.w3.org/TR/2026/CRD-css-color-4-20261204/#color-conversion-code)

正、反序各导出 80 张原尺寸候选成片，另有 8 张唯一目标的同图保色。两遍的新成片、同图检查和 20 张对照板共 108 个 PNG 逐字节一致。两遍回执保留处理次序，各项数值一致。独立复核全部候选哈希、全部颜色变化方向，并从导出重新计算 MIT 与无人左墙的 4 项测量。灰阶试块验证 0% 与 100% 端点保持，现有评分工作台的 4 项测试通过。验证仅覆盖研究工作台中的图片。候选未进入视频、课程产品或独立画质验收。

## 本机复现

固定沿用 `warmth-development-workbench-b` 的旧工作台出片，复核旧回执、分析身份、尺寸及像素哈希。候选只在测试进程的图片导出回调中启用。正序出片和评分用时 82.64、26.77 秒，反序为 81.23、25.41 秒。没有训练或下载。 [试验入口](../../experimental/adaptive-reference-20261113/probe_linear_light_strength.py)

~~~powershell
$r = 'experimental/adaptive-reference-20261113'
$b = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:NO_PROXY = '127.0.0.1,localhost'
$py = './.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_linear_light_strength.py" $b "$b/linear-light-strength-recheck-a"
& $py -X utf8 "$r/probe_linear_light_strength.py" $b "$b/linear-light-strength-recheck-b" --reverse
& $py -X utf8 -m unittest discover -s $r -p 'test_warmth_development_workbench.py'
~~~

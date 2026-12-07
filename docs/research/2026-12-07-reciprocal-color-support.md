# 反向颜色支持没有解决两组人像的青偏

用同一对照片交换输入，检查目标的颜色变化在反向推断里能否找到依据。第一组左浅背景的冷偏减少约 83%，但两颊没有参考颜色可用，脸部冷偏逐像素保留。第二组两颊冷偏只下降约 4.7%。作者暖调的保留和画面平滑度也退化。停止这套方案，试用和课程版暂不接入。 [本机实际出片](../../outputs/adaptive-reference-20261113/reciprocal-color-support-20261207-a/comparison.png) · [两款软件的原始对照](2026-12-07-current-course-vs-jianying.md)

## 怎么验证

固定 13 号、常规参考和目标。先得到原正向成片，再用同样模型交换输入。将参考原色和反向变化组成颜色近邻表；只有在目标正向输出色能于参考找到 4 RGB8 内的颜色时，才按反向所支持的正向幅度减弱该处调色。没有颜色支持的像素保持基线。两组剪映对照用实际 100% PNG，剪映 80 档预览只提供旧暖度比较读数。两组 REPID 作者对照保持 80% 及原有逐区门槛。整个推理只用普通参考及目标像素。 [事前协议](../../experimental/adaptive-reference-20261113/reciprocal-color-support-protocol.md) · [REPID 已知作者成片](2026-12-03-repid-shared-temperature-replay.md)

## 画面与读数

| 指标 | 原 13 号 PNG | 反向支持实验 |
| --- | ---: | ---: |
| 人像一双颊的青光冷向 | 35.37 | 35.37 |
| 人像一双颊的有意暖向 | 10.40 | 10.79 |
| 人像一左浅背景冷偏 | 10.21 | 1.78 |
| 人像二双颊的青光冷向 | 18.06 | 17.21 |
| 人像二双颊的有意暖向 | 10.74 | 10.39 |

表中单位为 RGB8 的区域红蓝差变化。13 号在本轮走研究 PNG 路径，数值与既有课程原版 MP4 对照有轻微差异。人像一青光输出中，两颊的反向颜色覆盖均为 0%，左浅背景为 98.0%。人像二青光输出左颊覆盖 18.5%，右颊为 0%。这一差异解释了规则为什么能动背景却触不到主要肤色问题。两组人像的暖调响应仍接近已知的剪映幅度；青偏下降未达到 25% 门槛。没有用放大后的人像去调整近邻半径。 [逐区数值和出片哈希](2026-12-07-reciprocal-color-support-evidence.json)

REPID 1831 参考关闭编辑时，脸部误差由 11.74 降至 4.45 RGB8，但作者暖调打开后，脸部暖调增量的投影由 44.7% 降至 9.5%，浅色区增量成为反向。这类情况不能把保住原色算作画质提升。

两组浅幕实际出现环带和颗粒状边缘。用旧成片相邻通道差至多 2、新成片至少 8 的条件复算，人像一青光成片有 64,192 条新增突变，其中 64,163 条发生在颜色支持开关的边界；另外两张有明显浅幕环带的图，突变发生在边界的比例均超过 99%。这表明硬切回退本身引入了退化。即使将边界做平滑，也还需要独立证据说明如何覆盖两颊并保住作者暖调。

## 复验

两遍分别用时 12.14 和 12.11 秒，33 张 PNG 与回执逐字节一致。另从落盘成片复算两组人像和两组作者的区域读数，核对了目标一两颊逐像素回退，以及同图、已知互逆色差和无颜色支持的控制。图像、权重以及评分模型保留本机。开发素材全部已用，未接入正式独立验收。

沿用[现有研究 Python 环境](2026-12-07-reference-toned-monochrome.md#复现)及 REPID 开发素材。与作者读数一致的 TensorFlow Lite 分割只用于离线测区。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& $py -X utf8 "$r/probe_reciprocal_color_support.py" $b 'docs/research' "$b/reciprocal-color-support-$stamp-a"
& $py -X utf8 "$r/probe_reciprocal_color_support.py" $b 'docs/research' "$b/reciprocal-color-support-$stamp-b" --reverse
~~~

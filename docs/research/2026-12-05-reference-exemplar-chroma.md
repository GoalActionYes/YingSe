# 外部照片作底色估计，减轻一处误染但未完整传出风格

用八张外部照片的相似区域估计参考中的物体底色，再把参考高于或低于该底色的冷暖变化迁移到目标。四个真实作者开发方向都未完整通过。在 REPID 1831 室内，未编辑参考造成的脸部误差由 11.74 降到 2.52 RGB8，浅色区由 12.90 降到 1.57。换成有意调色的参考后，这两处与作者目标的误差分别扩大到 15.81 和 16.67 RGB8。结束把这套固定图库色度残差作为完整候选。 [事前范围与门槛](../../experimental/adaptive-reference-20261113/reference-exemplar-chroma-protocol.md) · [全部区域、身份及复验](2026-12-05-reference-exemplar-chroma-evidence.json)

| 画面和读数 | 原 13 号 | 直接取参考色度 | 扣图库估计底色 |
| --- | ---: | ---: | ---: |
| REPID 1831，脸部关态误差 | 11.74 | 8.24 | 2.52 |
| REPID 1831，浅色区关态误差 | 12.90 | 3.26 | 1.57 |
| REPID 1831，脸部开态误差 | 8.54 | 17.82 | 15.81 |
| REPID 1831，浅色区开态误差 | 7.40 | 17.07 | 16.67 |
| Gold 200 室外，右颊关态误差 | 1.63 | 3.07 | 11.66 |
| Gold 200 室内，中性色开态误差 | 14.20 | 21.18 | 22.08 |

关态是参考未经作者编辑，成片与目标原图比较。开态是有意编辑的参考，成片与目标的真实作者编辑做 80% 强度合成后的结果比较。表内误差以 RGB8 平均绝对差计。两个状态和开关之间的变化都必须通过。原 13 号、13 号固定减半、直接取色和图库估计均为 0／4。 [REPID 本机对照](../../outputs/adaptive-reference-20261113/reference-exemplar-chroma-20261205-a/repid-1831/compare.png) · [Gold 200 室外本机对照](../../outputs/adaptive-reference-20261113/reference-exemplar-chroma-20261205-a/gold-statue/compare.png)

## 为什么保色能改善，风格仍会失真

REPID 1831 只看参考切换后的色度，图库法的脸部和浅色区幅度达到预计的约 82% 和 83%，直接取色的读数也分别约为 82% 和 83%。图库主要改变了起始颜色。图库法在该例开态保留了目标原亮度，离正确开态的脸部和浅色亮度还差 18.14 和 17.33 RGB8。原 13 号开态近似给出了正确的亮度，但在关态已让脸部和浅色区偏离 12.04 和 13.15 RGB8。用互补分量简单拼接因此仍会遇到未编辑参考的亮度误传。本轮两种颜色估计都保留原亮度，现有结果仅用于分辨这处退化，未另加拼接候选。

这一处的色度结果不能推广到室外人像。Gold 200 室外右颊的开关色度方向仍相反，投影为 −123%。候选在未编辑参考下也把脸调得偏红。图库来自 [SAGE-Color 展示的原内容照片](https://chenxib.github.io/sage-color/#results)，它们的拍摄和中性显影历史未知。每块的第三名匹配相似度中位数在所测参考中约为 0.24–0.51。该结果不能把经验近似解释成同材质、同灯光或真正原片。下一轮若重用这一证据，应先检验确有来源支持的底色或亮度观测能否区分参考自身亮度与作者编辑，再做出片对照。单靠更换图库大小或权重系数没有晋级依据。

## 复验范围

冻结 13 号与 DINOv2-small 对应模型。本轮复用八张固定下来的外部目标 JPEG，只读取内容图做图库统计。四个 Gold 200 与 REPID 方向使用普通参考和目标，离线答案与区域在预测文件落盘后用于评分。正、反序分别约 14.70 和 18.00 秒。24 张新 PNG、4 张图板与 2 份结果回执逐字节一致。复读成片，八个同图结果逐像素保持。两种新方法的逐像素亮度取整差最大 0.499 RGB8。独立复算完整分数及冷暖分量。原评分单元测试 4 项通过。没有新增素材下载或训练。正式独立评价、真人反馈与新版视频回归仍需过开发线的候选。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:USE_TF = '0'
$env:HF_HUB_OFFLINE = '1'
$py = '.tools/vision-advisor-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_reference_exemplar_chroma.py" $b "$b/reference-exemplar-chroma-recheck-a"
& $py -X utf8 "$r/probe_reference_exemplar_chroma.py" $b "$b/reference-exemplar-chroma-recheck-b" --reverse
& $py -X utf8 -m unittest discover -s $r -p 'test_warmth_development_workbench.py'
~~~

固定图片和完整成片保存在本机，图库输入仅用于此次本机开发研究。

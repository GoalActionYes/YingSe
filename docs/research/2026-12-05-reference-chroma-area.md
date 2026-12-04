# 降低参考大色块权重未同时改善保色和风格

在 13 号的正常出片路径中，只降低同亮度档内大片相近色的权重。参考亮度直方图、目标图、模型权重、强度及微调设置保持一致。四个等白色块条件和三个实拍条件中，1.3、13 号、13 号减半及新方法均有 **0／7** 个条件达到完整门槛。测试使用已用于开发的样例。 [事前协议](../../experimental/adaptive-reference-20261113/reference-chroma-area-protocol.md) · [等白色块来源](2026-12-05-equal-white-spectrum-contrast.md)

| 未换光的参考与目标测区 | 未调色参考下的误差，13 号 → 新方法 | 有意暖调传递幅度，13 号 → 新方法 |
| --- | ---: | ---: |
| MIT 左墙 | 12.83 → 11.58 | 58.5% → 41.2% |
| Beyond RGB 左墙 | 21.43 → 20.03 | 34.0% → 25.9% |
| Gros 左脸颊 | 6.60 → 6.73 | 53.8% → 61.5% |
| 等白色块 253 肤色 | 13.94 → 14.54 | 43.9% → 38.0% |
| 等白色块 282 中性色 | 9.20 → 10.54 | 53.6% → 49.0% |

误差是相对目标原图的平均绝对 RGB8 码值差，越小越好。幅度是开关参考中的有意编辑时，目标成片变化沿预期方向的投影。既有门槛同时检查未编辑时保色、编辑后接近期望、编辑响应和换光稳定性，误差上限为 3 RGB8，有明显信号时幅度要求为 75%–125%。全表保留换光条件和每个登记区域。 [全部数值与身份](2026-12-05-reference-chroma-area-evidence.json) · [本机左墙成片](../../outputs/adaptive-reference-20261113/reference-chroma-area-20261205-a/comparisons/capture/mit/compare.png) · [本机人像成片](../../outputs/adaptive-reference-20261113/reference-chroma-area-20261205-a/comparisons/capture/gros/compare.png)

七组的 28 个参考状态对应 24 个不重复输入对。所有参考的色度直方图都有变化，Cb、Cr 的概率绝对差之和分别为 0.053–0.417 和 0.054–0.382，参考 Y′ 条件逐值原样保留。目标出片的颜色有变化，但两处墙面保色的改善伴随风格减弱，Gros 脸颊的风格改善与未编辑时保色的变化方向也不同。相同光源的等白对照仍有明显偏色。这个结果收尾当前的固定面积降权方法。后续候选应能给出某个区域该保留或改色的依据，并同时把方向用在换光负例与已知编辑正例的真实出片上。

## 复现

复用此前的本机研究环境和已归档输入。调用原有 HTTP 上传、映射和 PNG 导出，通过独立实验引擎改变参考色度条件。两次全程分别为 195.61 秒和 194.75 秒，含开发图片出片和评分。两次的 134 张 PNG 逐字节相同，JSON 解析后的结果一致。三条正常工作台路径均保住同图，13 号基线的 28 张结果与归档逐像素一致。另从落盘图像复算了 240 条区域与光源条件读数，四项现有工作台测试通过。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:NO_PROXY = '127.0.0.1,localhost'
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_reference_chroma_area.py" $b "$b/reference-chroma-area-repro-a"
& $py -X utf8 "$r/probe_reference_chroma_area.py" $b "$b/reference-chroma-area-repro-b" --reverse
& $py -X utf8 -m unittest -q test_warmth_development_workbench
~~~

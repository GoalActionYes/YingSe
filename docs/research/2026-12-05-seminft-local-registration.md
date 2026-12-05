# 局部位置校正后，参考颜色仍不足以重放

在 Synthetic50 相关视频画面中，上一轮有 14 组通过整体几何，只有 4 组有足够共同图块进行颜色拟合。用局部位移进一步对齐后，只有 2 组同时具备两种方法需要的颜色留出数据。这两组的结构对应变好。固定为两边共用的图块后，留出颜色误差分别下降约 0.33 RGB8，仍明显高于 1.5 RGB8 上限。全量 50 组沿用原 13 号成片。 [事前协议](../../experimental/adaptive-reference-20261113/seminft-local-registration-protocol.md) · [上一轮原尺寸成片](2026-12-05-seminft-shared-frames.md)

## 局部对应和颜色检查

固定原整体几何准入、共同图块、三次颜色拟合、原校验门槛及 80% 强度。在原有重叠区追加双向 DIS 光流。只读取两张普通图片，往返位置不一致的点和较大位移排除。位移仅用于取得参考图的对应颜色，目标图位置和导出尺寸保持原样。合成控制包含已知逐行位移，恢复的中位位移误差为 0.205 像素，梯度相关从 0.670 升到 0.990。 [DIS 方法](https://arxiv.org/abs/1603.03590) · [OpenCV 实现说明](https://docs.opencv.org/4.x/de/d4f/classcv_1_1DISOpticalFlow.html)

| Synthetic50 可配对条件 | 有效范围内梯度相关，整体 → 局部 | 原规则下留出均误差，整体 → 局部 | 两边共用图块的留出均误差，整体 → 局部 |
| --- | ---: | ---: | ---: |
| 0020 | 0.692 → 0.842 | 6.06 → 5.02 | 5.14 → 4.82 |
| 0026，厨房人像 | 0.560 → 0.874 | 3.98 → 4.12 | 4.06 → 3.74 |

误差单位是 RGB8。共用图块复核在主试验完成后执行，复用同一拟合器和同一门槛，只用两次都入选的图块重拟合并在相同留出图块上比较。0026 全部入选图块的误差稍升，共用图块的误差下降，表明本组比较受有效区域变化影响。0020 和 0026 共用块的局部拟合 P95 分别为 13、10，超过既定上限 4。编号 0001 和 0019 在加入往返校验后只剩 1／1 和 1／2 个拟合／检验块，转为缺测。只得到 2 组可比颜色结果，低于事前至少 3 组的总体判定条件。 [逐例数值与同块复算](2026-12-05-seminft-local-registration-evidence.json)

另有四个真实换光方向。复印室两向在共用图块上也产生小幅误差降低，颜色留出误差仍为 7.11、6.89 RGB8。客厅两向失去足够共同图块。四项都沿用原版输出。位置更准本身不能决定参考里的变化是否应迁移。连续两轮相关画面匹配均无新成片通过，结束这一固定方案，已有成片保留作后续开发对照。 [原实拍条件](2026-12-03-mit-raw-crossed-opposed.md) · [厨房人像本机图板](../../outputs/adaptive-reference-20261113/seminft-local-registration-20261205-a/new/synthetic/0026/compare.png)

## 复验与回退

读取上一轮已核验的正常工作台导出和回执。正序、逆序分别为 36.98 秒、37.08 秒，108 张本轮成片及图板和两份 JSON 逐字节相同。另核对全部 54 个新输出与 13 号原成片逐像素一致，并验证拆分共用拟合函数后原 54 条路径和读数没有变化。工作台四项既有测试通过。脚本属于开发验证，无需更改课程版或稳定版配置。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_seminft_local_registration.py" $b "$b/seminft-local-registration-repro-a"
& $py -X utf8 "$r/probe_seminft_local_registration.py" $b "$b/seminft-local-registration-repro-b" --reverse
& $py -X utf8 -m unittest -q test_warmth_development_workbench
~~~

# 用目标原图重放旧调色响应，局部和全局正例仍未过线

按重新确定的产品方向，本轮从成片检查一件事。把目标原图当底图，再提前给出要调的范围，1.3 和 13 号现有的颜色变化能否保住所需参考风格？用两个版本的旧成片逐像素求最佳力度后，**暖墙 0／2、暖肤 0／6、Film B 0／6 完整通过**。已知无需修改的六个无人浅墙组合直接复制原图。结论支持把旧输出的力度控制留作对照，把优先投入放到生成合适的颜色变化。[事前协议](../../experimental/adaptive-reference-20261113/target-anchored-response-gain-protocol.md) · [逐区域数值和哈希](2026-11-30-target-anchored-response-gain-evidence.json)

## 固定比较

复用正常工作台在 80% 强度导出的两版照片。对每档参考分别取开态减去同灯关态，从目标原图加回这段有正负号的 RGB8 变化。原版复用两套成片。三个离线重放分别使用 13 号现有方向、1.3 现有方向，以及在两个方向中逐像素择优。对于一个像素，RGB 三通道和两档灯共用一个非负增益，择优臂在两档灯中也使用同一版。预取整结果必须在 0–255 内，取最近整数时平局取偶数。关态固定为目标。宽幅、位置及逐通道误差都与旧基线分别比较。[同入口两版基线](2026-11-29-warmth-development-workbench.md)

离线已知两灯档共用的目标效果。暖墙限制在原清单的编辑外接矩形内，暖肤限制在原羽化权重大于零的范围内，允许在各自范围内自由估计增益。Film B 允许整图。暖墙和暖肤的正确开态均未改动登记范围外的像素。实验沿用既有 RGB8 和空间评分。输入真值、配对参考及人工范围只用于离线求解与评分。

## 实际可达成片

| 组别 | 原 1.3 | 原 13 | 只重放 1.3 | 只重放 13 | 逐像素择优重放 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 暖墙完整通过 | 0／2 | 0／2 | 0／2 | 0／2 | 0／2 |
| 暖肤完整通过 | 0／6 | 0／6 | 0／6 | 0／6 | 0／6 |
| Film B 完整通过 | 0／6 | 0／6 | 0／6 | 0／6 | 0／6 |
| 已知无编辑的无人浅墙控制 | 0／6 | 0／6 | 6／6 | 6／6 | 6／6 |

MIT 左墙在择优重放时，偏离预期的误差从原 13 号的 13.06／16.41 降至 3.54／3.93 RGB8。已知关态从目标原图起步，偏移按构造归零。暖色响应从 6.66%／4.48% 提升到 47.39%／45.97%，仍低于 75% 下限。Beyond RGB 的暖色响应只到 5.65%／10.59%。暖肤 2 ← 3 的左颊能达到预期暖色幅度，但冷灯条件的响应误差仍为 5.23 RGB8，跨灯差为 3.88。Film B 01 ← 02 的右白幕择优成片仍有 5.33 RGB8 跨灯差。这些片均保留为具体反例。[MIT 成片对照](../../outputs/adaptive-reference-20261113/target-anchored-response-gain-a/comparison/wall/mit/comparison.png) · [Beyond RGB 成片](../../outputs/adaptive-reference-20261113/target-anchored-response-gain-a/comparison/wall/beyond_rgb/comparison.png) · [暖肤成片](../../outputs/adaptive-reference-20261113/target-anchored-response-gain-a/comparison/skin/2-from-3/comparison.png)

## EGM 复核及下一版决定

逐像素的绝对误差是分段线性函数。按各通道变化幅度加权取断点中位数，可求出同一个非负增益的最小误差，再按两灯的共同色域限制。取整最多让单通道误差减少 0.5。因而在固定原图关态和作用范围下，两档合并的预取整平均下界若超过 3.5 RGB8，至少一档必然超过 3 RGB8。用此规则可排除两处暖墙、五组暖肤和一组 Film B。此下界不指定失败的是哪档灯。

再让每档独立选版本及力度，同时去掉范围和预取整色域的限制。Beyond RGB 左墙两档的误差下界为 6.00／5.78 RGB8。五组暖肤和两组 Film B 也分别有至少一个必过测区超过 3.5。这份下界仍限定每个像素只沿一套旧颜色变化方向，且输出无裁切。MIT 的独立下界为 3.28／3.44，未排除各灯独立最优通过，仍有共享力度、预取整色域和范围等约束的联合影响。不能从某个最小误差成片不满足投影或跨灯稳定，推出全部可行成片都不通过。任意混合两个方向、旋转颜色方向或新增预测分量都在本轮范围外。

下一版的首要任务应是从普通参考与目标中估出新的颜色变化，随后再决定它作用到哪里、用多大力度。单调缩减旧效果，以及只把旧偏差从输出扣掉，对有意暖墙、暖肤与全局 Film B 都不够。当前没有达到开发门槛的产品候选。完整独立图像、真人评价、手动功能与视频验证仍按原要求保留。当前空间效果依赖像素位置，普通 CUBE 只能保存全局颜色映射。[旧分带扣偏反例](2026-11-29-grade-drift-removal.md) · [目标作用区的表达验证](2026-11-24-matched-wall-warmth-grid.md)

## 复现和核验

两遍出片及评分分别耗时 86.52 和 85.38 秒。每遍 460 张 PNG、两份 JSON，共 462 文件逐字节一致。160 张基线照片与原工作台 PNG 一致，另核对 156 张已知关态及无需修改的控制。逐像素断点枚举独立重算 26 个测区，在 3,584 个单版像素和 1,792 个择优像素上复核可表示范围及取整误差。四项原工作台评分测试通过。无训练、无新依赖。全部照片、运行环境和权重保留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/test_warmth_development_workbench.py
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_target_anchored_response_gain.py $base "$base/target-anchored-response-gain-new"
~~~

新目录中 `fits` 保存原区域下界，`cases` 保存取整成片的全部分项。断点复核可逐像素枚举零、有效预期位移除以对应实际位移所得的非负断点，以及有限色域上限，再在同一测区求均值。

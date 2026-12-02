# 固定视觉模型漏掉了全部已知暖调

把本机 Qwen3-VL 从「给出调色数值」改为只判断参考是否有额外加暖。模型直接看一张参考和另一场景的目标。三套素材的 24 个输入在两种选项次序中都选择了未编辑，未编辑参考判断正确 12／12，有意加暖参考为 0／12。固定筛查未通过。这些成片逐像素保留原图，因此避免了染色，也丢掉了有意的参考暖调。[事前协议](../../experimental/adaptive-reference-20261113/vision-warmth-intent-protocol.md) · [人像并排图](../../outputs/adaptive-reference-20261113/vision-warmth-intent-20261203-a/gros/png/comparison.png)

## 普通两图如何出片

复用已登记的两档换灯实拍，每档各有同一色表的开、关两个状态，并各保留 PNG 和 JPEG 重存。MIT 与 Gros 为两个达到近似色验证条件的来源，共四张实拍底图、八个编辑状态、16 个文件编码对照。Beyond RGB 未达近似色匹配条件，另保留八个边界输入。同区颜色相近时，整图仍可能有曝光、白平衡和人物位置差异。模型只读像素和固定问题，目标图作为另一场景的上下文。每个来源只用同一个目标，未分别测量目标图对预测的增益。

两次选择让 A、B 的描述换位，提取首个回答位置的原始分值。核验两项在模板该位置分别为 token 32 和 33。只有两个位置的判断相同才用于渲染。有意后期的真值标签是「是否另外应用固定暖调」，它与实拍灯档可以同时存在。各次判断能在「保留原目标、用同一固定色表调色」之间选，判定不一致回退到既有 13 号。已知配方只用于这一道封闭选择试验，生成候选后才登记匹配标签和目标答案。13 号原输出及其减半版用同一输入评分，沿用 80% 强度基线。发现任何分项退化都保留。

| 来源 | PNG 判断正确 | JPEG 判断正确 | 候选整图暖调响应 |
| --- | ---: | ---: | ---: |
| MIT，浅墙 | 2／4 | 2／4 | 0% |
| Gros，人像与白幕 | 2／4 | 2／4 | 0% |
| Beyond RGB，边界压力 | 2／4 | 2／4 | 0% |

48 个判分次序中，已编辑项相对未编辑项的分值差均为负，范围 −3.375 至 −0.875。按同一灯档比较，两种次序的平均差仅有 4／12 项随编辑开关向正确方向移动，Gros 为 0／4。原始分值用于描述判断，不作为置信概率或事后调阈值的依据。所有完整画质组合均未通过。

## 去留与复现

在已知候选的有意暖调全部漏掉的情况下，停止这一套固定视觉判断。该结果不能判断其他图像模型或不同输入信号能否改善。普通参考来源的作者意图识别、独立成片、真人评价和视频验收仍待完成。稳定版继续用 1.3。

两遍出片分别用时 117.11 和 90.05 秒。固定权重和加载器沿用既有视觉模型，判定日志与图片均保留。两遍 37 份文件逐字节一致。复核从记录分值重建 24 项决策，从落盘成片检查像素选择，再用现有评分器重新计算各区指标。原始照片、生成图、模型权重和环境留本机。[数值摘要](2026-12-03-vision-warmth-intent-evidence.json)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:HF_HUB_OFFLINE='1'
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$python='./.tools/vision-advisor-env/Scripts/python.exe'
$root='experimental/adaptive-reference-20261113'
$a="$base/vision-warmth-intent-replay-a"
$b="$base/vision-warmth-intent-replay-b"
& $python "$root/probe_vision_warmth_intent.py" $base "$base/openstill-look-intake-source" $a
& $python "$root/probe_vision_warmth_intent.py" $base "$base/openstill-look-intake-source" $b
& $python "$root/verify_vision_warmth_intent.py" $base "$base/openstill-look-intake-source" $a $b "$base/vision-warmth-intent-replay-checked.json"
~~~

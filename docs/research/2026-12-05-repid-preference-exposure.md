# 真人偏好能区分同图成片，但未能帮映色判定该不该压暗

2026 年 12 月 5 日。使用公开 REPID 的成片偏好拟合辅助判断。在来源分开的官方测试集，强偏好方向准确率为 83.92%，比总选更亮版本的 66.73% 高 17.19 个百分点。放到映色同一批曝光成片，规则没有改选任何一张。五个完整人像开发组合仍为 0／5，四个原作者方向与旧亮度匹配一致。 [事前协议](../../experimental/adaptive-reference-20261113/repid-preference-exposure-protocol.md) · [数值证据](2026-12-05-repid-preference-exposure-evidence.json) · [本机成片](../../outputs/adaptive-reference-20261113/repid-preference-exposure-20261205-a/compare.png)

## 问题和改动

直接比较参考亮度或神经网络曝光残差时，既有 66 个输入中有 61 个给出相同选择。独立的真人偏好可能提供避免错误曝光的依据，因此本轮只改选择决策。模型从两份发布表中读取六个成片颜色统计与偏好均分。使用 3,698 个训练场景的 55,470 项拟合二次岭回归。官方测试含另外 1,283 个场景与 18,995 项。两份表合计 69,365,420 字节，来源已固定。只使用成对汇总数值，没有下载原图或采集新的评审。 [REPID 研究论文](https://www.nature.com/articles/s41598-026-54744-1) · [发布版本与标注许可](https://huggingface.co/datasets/vsevolodpl/REPID/blob/62b05892a8b5344fa5fd2d321120a314b071ae97/README.md) · [前一轮真实成片](2026-12-05-exposure-residual-selection.md)

映色比较两份已生成的成片，一份保持原曝光，另一份由普通双图的亮度匹配选出。两份中的暖度、渲染器和 80% 强度相同。默认用后一份。只有对前一份的偏好分数至少为 0.65 才更换。该模型的输出是拟合分数。作者的真实偏好是针对 REPID 样例投出的票，只用于训练和公开测试指标。

| 检查 | 结果 |
| --- | --- |
| REPID 官方测试有强偏好的 10,117 项 | 本方法 83.92%，选更亮 66.73%。 |
| REPID 模型强判断覆盖 | 4,691／18,995 项，24.70%。这些项中，发布均分有方向的预测准确率 89.41%。 |
| 映色成片 | 0／66 改选，5 对输入候选本身完全相同。原有暖调与曝光的联合检查 0／5，原作者方向 4／4。 |

## 为什么统一放宽阈值也不能通过

Linus 目标使用 Gros 换光参考时，旧亮度选择整个开发组未达标。要影响其中任何一张，零曝光选择阈值必须不高于 **0.505301**。另一方面，Gros 目标用真实作者的参考核对有意压暗时，未编辑和有意编辑两张参考的零曝光偏好分数分别都至少为 **0.562190**。阈值一旦放宽到足以影响前一组，就会让后一组的两个状态都采用零曝光。直接重读零曝光成片，两侧脸颊的方向变化都只有 −0.0722 RGB8，过不了至少压暗 1 RGB8 的原有作者门槛。因此这个分数和固定阈值无法同时达到这两项要求。无需选另一个阈值继续追分。

这项证据结束当前偏好阈值的用法。公开偏好数据对评估人喜欢哪种成片有帮助。它在当前双图任务中无法稳住作者指定的曝光变化和不该改变的浅色区。后续验证需要能区分参考里的实际拍摄明暗与后期改动的新信息。软件、最终独立素材及真人评价均没有因这次试验改变。

## 复现

两遍正反序耗时 39.53 秒、40.14 秒。两遍完整评分 JSON 和各 66 张选中 PNG 逐一校验一致，且全部选中图片与旧亮度成片相同。从原始输出重新测了上述作者压暗错误。11 项既有工作台与色彩读图测试通过。外部表和完整成片留本机。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_repid_preference_exposure.py" $b "$b/repid-human-preference-20261205" "$b/repid-preference-exposure-repro-a"
& $py -X utf8 "$r/probe_repid_preference_exposure.py" $b "$b/repid-human-preference-20261205" "$b/repid-preference-exposure-repro-b" --reverse
& $py -X utf8 -m unittest test_spatial_store test_triplet_color
~~~

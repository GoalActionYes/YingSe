# 参考人物和背景的色彩有共同影响，扣除背景仍未改善调色

固定目标图和 13 号的 80% 强度，把同一参考分别保留原色、只保留人物色、只保留背景色、全部转为等亮度灰度。20 个参考状态均有自动分区支持。其中 13 个状态在脚本作用区内，人物和背景一起变色带来的额外色度变化超过 1 RGB8。使用这部分信息分别生成了两组普通双图候选。两组候选和原 13 号的完整通过均为 **0／8**。 [事前协议](../../experimental/adaptive-reference-20261113/reference-person-background-interaction-protocol.md)

## 如何判断这部分变化是否有用

既有诊断发现只换参考背景就会改变目标人物颜色，但无法回答背景单独出现与人物、背景同时出现时产生的变化是否相同。本轮从完整 13 号成片里扣除背景单独造成的色度变化，保留人物与背景共同发生的部分。对照臂扣除背景的总影响。两臂均使用相同自动分区、保持原 13 号的码值亮度，并在超出色域时将修正向量等比例缩短。模型和像素映射仍使用旧工作台。人工区域与作者结果只在预测落盘后评分。灰度替换会改变正常参考分布。测得的交互属于这四种输入的差异，尚无法据此判断拍摄光和作者调色分别占多少。 [旧背景扣色结果](2026-11-18-bg-real-spill-decomposition.md) · [旧同类替换结果](2026-12-05-reference-class-ablation.md)

| 案例和测区 | 13 号 | 仅扣背景单独影响 | 扣背景全部影响 |
| --- | ---: | ---: | ---: |
| 蓝绿天空，手臂相对原图误差 | 40.14 | 39.55 | 39.61 |
| 树木，绿色方向读数 | 17.68 | 17.68 | 17.68 |
| 树木，肤色相对原图误差 | 31.99 | 35.03 | 35.04 |
| 浅墙，原参考第一档关态相对原图误差 | 21.43 | 21.43 | 21.43 |
| Film B 暖灯右侧投影幕，有意效果幅度误差 | 2.95 | 3.14 | 3.30 |

表中误差和方向幅度以 RGB8 码值表示。蓝绿天空和树木例的风格方向均保留，天空例的手臂略有改善。只扣背景单独影响后，树木例中人物明显发灰，肤色误差超出预设退化限制。Film B 右侧投影幕响应误差上升至 3 RGB8 门槛外。扣除背景总影响的对照额外损失 Film B 三项原有通过项。 [本机树木成片](../../outputs/adaptive-reference-20261113/reference-person-background-20261206-a/trees-summary.png) · [本机 Film B 成片](../../outputs/adaptive-reference-20261113/reference-person-background-20261206-a/film/01-from-02/comparison.png)

浅墙案例中最大的交互色度幅度为 5.17 RGB8，但它是在自动分区选中的 0.49% 像素范围内测得。事后用原有离线标注检查，左墙测区的 5,200 个像素、旁边保护区的 3,504 个像素都未被这次自动规则覆盖。因此这张浅墙成片未改善，也不能用 5.17 说明左墙本身有这么大的交互。树木场景的 36 个肤色测量像素全部得到自动覆盖，肤色仍向坏的方向变化。与原图相比，13 号在该区平均增加红、绿、蓝约 42、31、21 码值，主候选则分别增加 17、36、51。亮度变化均约为 32.9 码值，退化出现在色度方向上。扩大覆盖无法解决这一反例。 [本机浅墙成片](../../outputs/adaptive-reference-20261113/reference-person-background-20261206-a/wall/beyond_rgb/comparison.png)

## 复现和路线决定

停止用这组固定背景差值直接修正颜色。后续若测试新的自动方法，需要在目标保色区覆盖充分的前提下，检查色彩方向是否吻合真实作者效果，再考查作用区和边缘。现有开发结果仍未达到进入独立图片、真人评价与视频验证阶段的条件。

正序与反序分别用时 230.31 秒和 248.73 秒。每遍逐文件核对 204 份预测、参考、同图、自动权重和对照图，文件哈希全部一致，两轮评分一致。20 张 13 号正常成片逐像素符合原档案，8 张同图保持不变，既有 4 项评分测试通过。文本回执顺序不同，核对的是输入、结论和文件身份。 [数值与复验摘要](2026-12-06-reference-person-background-interaction-evidence.json)

沿用 [SegFormer 和 13 号本机工作台环境](2026-12-05-reference-class-ablation.md#本机复现)。从仓库根目录分别运行正序和反序命令。使用已登记的开发素材，自动分区图及所有媒体留在本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/vision-advisor-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_reference_person_background.py" $base "$base/reference-person-background-recheck-a"
& $py -X utf8 "$r/probe_reference_person_background.py" $base "$base/reference-person-background-recheck-b" --reverse
~~~

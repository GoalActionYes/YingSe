# 局部保护未能修复普通跨场景双图的主要偏色

用稳定版 1.3 和 13 号对同一参考图、目标图正常导出的成片，作为冻结局部规则的两条输入。两遍共覆盖 12 个开发方向，其中 11 个可评分。局部方案的完整通过数为 0／11。森林人像的浅色误差有局部改善，整图风格仍未达到门槛。此前在已知编辑下成立的局部保护，这次缺少正确的底层颜色变化可供保留。 [事前协议](../../experimental/adaptive-reference-20261113/ordinary-local-response-protocol.md) · [公开展示成片对照](../../outputs/adaptive-reference-20261113/ordinary-local-response-20261206-a/gallery-compare.png) · [REPID 成片对照](../../outputs/adaptive-reference-20261113/ordinary-local-response-20261206-a/repid-compare.png)

| 案例和测区 | 原 13 号 | 局部保护 | 同改动量全图混合 |
| --- | ---: | ---: | ---: |
| 森林人像浅色误差 | 18.60 RGB8 | 16.17 RGB8 | 17.41 RGB8 |
| 森林人像整图风格幅度 | 61.8% | 59.3% | 60.3% |
| 湖边人像脸部响应幅度 | −6.6% | −6.6% | −13.2% |
| 海岸浅色误差 | 19.35 RGB8 | 20.19 RGB8 | 19.19 RGB8 |
| REPID 0804 脸部，给有意暖调参考 | 8.90 RGB8 | 8.90 RGB8 | 8.89 RGB8 |

森林人像浅色误差确实降了 2.43 RGB8，但该区域的风格幅度也从 70.1% 降至 65.5%，整图仍弱。海岸浅色误差增加了 0.85 RGB8，虽未越过事先设置的 1 RGB8 退化汇报线，仍保留这张反例。REPID 两个无新编辑的参考方向仍在脸部或浅色区明显改色。12 个方向中的花树人像照常出片，目标和公开展示图尺寸不一致，保留缺测。

## 两条调色结果能做到的上限

另做离线能力检查。即使评分时给出正确成片、允许每个像素自由选择 1.3 与 13 号的混合比例，11 个可测方向的最小整图误差仍都超过 3 RGB8。湖边脸部的最佳可能风格幅度仍为 −6.6%，最低可能误差为 61.24 RGB8。森林人像浅色的最低可能误差为 9.64 RGB8。上限和下界分别计算，只约束这两套固定成片之间的混合。获得正确的参考颜色变化需要超出当前两条输出的调整能力。

结束把 1.3 和 13 号现有输出直接交给低彩度限制这一条路径。上一阶段在已知局部编辑时的保护收益留作对照。当有新参考信息能生成对得上目标的变化，再考查局部保护是否能避免放大偏色。当前研究分支的算法、课程版和稳定版仍按各自的已有版本运行。

## 复验与复现

正序 60.91 秒，反序 39.89 秒。两遍各 24 份候选成片及两个对照板逐件一致，预测回执的案例顺序不同，数值和文件指纹相同。另复算 144 项区域分数，4 项工作台回归通过。同图保持和高饱和负例继续通过。评分使用已有目标图、公开展示成片或 REPID 固定编辑结果，均未进入预测步骤。上述资料全部是开发案例，正式独立集和真人评价都待有效候选出现后开展。 [数值、响应区间和复验](2026-12-06-ordinary-local-response-evidence.json)

沿用 [公开画廊的本机资料和环境](2026-12-05-sage-gallery-colour-replay.md#复现和来源) 和旧 REPID 资料。正反序使用不同的新目录。图片、不随源码提供的环境与成片文件留本机。

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_ordinary_local_response.py" $b "$b/ordinary-local-response-repro-a"
& $py -X utf8 "$r/probe_ordinary_local_response.py" $b "$b/ordinary-local-response-repro-b" --reverse
& $py -X utf8 "$r/verify_ordinary_local_response.py" $b "$b/ordinary-local-response-repro-a" "$b/ordinary-local-response-repro-b"
~~~

# 同内容逆向对照还原了已知暖调，模型仍无法决定是否撤销

此前，本机视觉模型直接看参考和另一个场景的目标时，漏掉了全部已知暖调。本轮换成同内容的两种解释。用一张普通参考生成一个尝试撤销暖调的版本，再把两张画面分别以正序和逆序交给同一模型。24 个输入均通过逆向图的正向重放检查。48 次 A／B 判分全部偏向先展示的图片，换序后 24 个判断全部反转。按原门槛，24 张目标成片均回到 13 号输出。 [事前协议](../../experimental/adaptive-reference-20261113/vision-warmth-inversion-protocol.md) · [此前的直接判断](2026-12-03-vision-warmth-intent.md)

## 逆向恢复得怎样

对一张参考，只用已登记的暖调和当前像素估算可能的早期颜色。每个像素最多八次用正向重放的误差做更新，保留重放误差最小的一次。这个步骤在 448 像素以内的显示图上执行，色表和强度与旧开发对照一致。24 张参考的正向重放误差为 0.021–1.131 RGB8，未超过预设的 2。未编辑的实拍输入也通过重放线，说明「能还原出一个解释」与「这个解释来自真实拍摄」需要分别判断。

| 有意暖调参考 | 撤销前相对实拍底图的平均误差 | 撤销后相对实拍底图的平均误差 |
| --- | ---: | ---: |
| MIT 固定灯与换灯的 PNG | 5.91–6.00 | 0.26–0.44 |
| Gros 固定灯与换灯的 PNG | 6.04–6.26 | 0.11–0.15 |
| Gros 固定灯与换灯的 JPEG | 6.13–6.59 | 0.76–0.80 |

误差单位为 RGB8 MAE。实拍底图用于出片后的离线比较。模型只看参考及从同一参考生成的逆向图。针对位置偏好的读数只对应本机固定模型、当前提示、A／B 的单 token 判分和这些场景。保持两次一致的规则后，当前方法未形成可通过开发门槛的成片，结束这项判断。保留同内容逆向对照，作为检查未来候选是否真的区分现场暖光与额外暖调的材料。 [Gros 本机对照](../../outputs/adaptive-reference-20261113/vision-warmth-inversion-20261205-a/gros/png/comparison.png) · [数值和文件回执](2026-12-05-vision-warmth-inversion-evidence.json)

## 核验及复现

输出目录建立后两遍用时约 36 秒和 35 秒，另有模型加载。正反序 78 张 PNG 逐字节一致。数据报告的字段顺序不同，两份回执分别校验后，模型分数、判断和成片评分一致。重读落盘图复核 24 个判断的正向重放误差、读数、回退及画质分项。既有工作台相关测试四项通过。未下载新依赖或接入软件。

复用[已固定的本机视觉模型和研究依赖](2026-12-03-vision-warmth-intent.md#去留与复现)，使用已归档场景与色表及新的输出目录。

```powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/vision-advisor-env/Scripts/python.exe'
$source = "$b/openstill-look-intake-source"
$a = "$b/vision-warmth-inversion-repro-a"
$c = "$b/vision-warmth-inversion-repro-b"
& $py "$r/probe_vision_warmth_inversion.py" $b $source $a
& $py "$r/probe_vision_warmth_inversion.py" $b $source $c --reverse
& $py "$r/verify_vision_warmth_inversion.py" $b $source $a $c "$a/verified.json"
```

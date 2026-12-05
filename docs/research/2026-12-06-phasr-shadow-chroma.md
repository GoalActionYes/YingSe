# 按阴影提亮区域比较色差，仍无法区分换灯和后期暖调

上一轮 PhaSR 光照还原后的整图红蓝读数只判对 4／16。本轮复用该模型的同一批落盘结果，按还原亮度分档，比较明显提亮像素与亮度变化很小的像素。问题是，同一张参考里受光区域的颜色变化是否能提供整图统计漏掉的信息。判定只读取参考图及该图的还原结果，保留原有跨来源门槛。16 项均弃判。 [事前协议](../../experimental/adaptive-reference-20261113/phasr-shadow-chroma-protocol.md) · [上次整图读数](2026-12-05-phasr-capture-edit.md)

| 来源 | 原始灯光，未编辑 PNG | 原始灯光，暖调 PNG | 换灯，未编辑 PNG | 换灯，暖调 PNG |
| --- | ---: | ---: | ---: | ---: |
| MIT 复印室 | −0.1047 | −0.1458 | −0.1005 | −0.1104 |
| Gros 人像 | 缺测 | 缺测 | 缺测 | 缺测 |

复印室各状态的 PNG 与 JPEG 都有 5–6 个可比较亮度档，两个灯档在加暖后的分数均下降。复印室 PNG 的开关间隔为 −0.0453，低于 0.02，无法按原规则得到可转用阈值。Gros 人像八张参考中，明显提亮的可用像素为 12,463–37,001，亮度变化很小的可用像素只有 1–15 个，每个状态都没有达到任何一个分档要求；以人像做校准也得不到阈值。缺测占 8／16。校准失败使两种编码的 16 项最终均弃判。 [逐档数值和哈希](2026-12-06-phasr-shadow-chroma-evidence.json)

本机对照图从左到右为参考、PhaSR 输出和分组。橙色区域是明显提亮的像素，蓝色区域是亮度变化很小的像素。基础灯光未编辑的人像中，模型将脸和大面积背景同时提亮，黑衣还出现青灰色。只有提高亮度这一现象不足以确定真实的阴影归属。复印室有对照像素，分组也没有提供可转用的暖调方向。结束将这批 PhaSR 还原值及其局部提亮读数用于自动判断暖调来源。该结论限于冻结的模型输出、读数和开发样本。 [人像本机对照](../../outputs/adaptive-reference-20261113/phasr-shadow-chroma-20261206-a/gros-png-base-off.png) · [复印室本机对照](../../outputs/adaptive-reference-20261113/phasr-shadow-chroma-20261206-a/mit-png-base-off.png)

此次没有通过实际调色试验的准入线，未产生候选成片。1.3 与课程候选继续提供演示；普通双图的画质升级、独立真人评价及视频验收仍未完成。已有两套旧输出的混合也无法补出正确方向，下一项实验应要求能在普通参考中取得不同来源的证据，并直接检验它是否能给出过去缺失的方向。 [固定成片混合的限制](2026-12-06-ordinary-local-response.md)

## 复验

沿用 [PhaSR 的已固定输出](2026-12-05-phasr-capture-edit.md#运行与复现)。本轮只需已有 Python、NumPy、Pillow 与原校准模块的本机依赖。两遍分别耗时 0.73 秒和 0.59 秒。16 张分组图和 JSON 逐字节一致。独立以逐像素方式从旧文件重新计算线性亮度和对数比，核对 96 个亮度分档、16 个分数及两次留源判定。工作台 4 项回归通过。照片、还原数组和分组图保留本机。

~~~powershell
$root = 'Q:/'
$exp = "$($root)experimental/adaptive-reference-20261113"
$base = "$($root)outputs/adaptive-reference-20261113"
$py = "$($root).tools/adaptive-env/Scripts/python.exe"
$env:PYTHONPATH = "$root;$exp;$($root).tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;$($root)experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$prior = "$base/phasr-capture-edit-20261205-ready-a"
& $py -X utf8 "$exp/probe_phasr_shadow_chroma.py" $prior "$base/phasr-shadow-chroma-recheck-a"
& $py -X utf8 "$exp/probe_phasr_shadow_chroma.py" $prior "$base/phasr-shadow-chroma-recheck-b" --reverse
& $py -X utf8 -m unittest discover -s $exp -p 'test_warmth_development_workbench.py'
~~~

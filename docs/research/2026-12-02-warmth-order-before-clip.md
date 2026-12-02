# 暖度分数在同来源有效，跨来源需要额外证据

复核了「只借暖调」试验中频繁触及上限的暖度分数。移除数值上限后，MIT 和 Gros 各自都能把有意加暖的参考排在本组未编辑参考之上。把两个来源合并后，MIT 的两张未编辑参考又排在 Gros 的两张暖版之上。这个反序在 PNG 与 JPEG 两种输入中都出现。结束只靠重设上限或统一阈值解决普通两图偏色的做法。 [上一轮成片](2026-12-02-portrait-warmth-only.md) · [事前协议与跨来源补查](../../experimental/adaptive-reference-20261113/warmth-order-before-clip-protocol.md)

## 区别发生在哪里

同一 `golden-hour` 配方分别用于各来源的两档真实拍摄参考。每档保留未编辑和有意暖调两个状态，复用已登记的全尺寸 PNG 与 JPEG85／4:2:0。一次推理只读一张参考，按既有 144 像素预览复算暖度。旧训练名册、归一化和系数保持固定，同时核对既有压力测试及受控数据的限幅后预测。档案中的配对关系用于比较顺序。

| 来源 | 原始最小暖版分数减最大未编辑分数，PNG／JPEG | 旧限幅后的结果 |
| --- | ---: | --- |
| MIT 复印室 | +0.09523／+0.09285 | 每种编码的四张参考都成了 +0.16 |
| Gros 人像 | +0.07722／+0.07161 | 原有顺序保留 |
| Beyond RGB，近色幅度未达入组线 | +0.00497／+0.00437 | 每种编码的四张参考都成了 +0.16 |
| MIT 与 Gros 合并 | −0.33191／−0.33506 | 原来的跨来源反序仍在 |

正数表示本组最低暖版仍高于最高未编辑图。合并后，每种编码都出现 4 对严格反序。一条统一阈值如果保留 4 张暖版，4 张未编辑参考里会误加暖 2 张。如果不误加暖，只能保留 2 张暖版。因此单调调整同一个分数，无法同时满足这批参考曝光和用光变化下的严格排序。各组来源已经用于开发，编码重复不计作新场景。 [共同配方的来源和准入](2026-11-30-global-warm-light-look-overlap.md)

## 在同一目标上的成片取舍

用最高分的 MIT 未编辑图和最低分的 Gros 暖版，分别给同一张浅色背景人像出片。按「保住全部暖版」的阈值，两张参考都让目标加暖；按「不误染未编辑参考」的阈值，两张目标都保持原样。左侧是两种参考和共同目标，右侧是两个阈值实际渲染的结果。两臂使用相同 0.10 暖度和 80% 强度，阈值来自登记标签，只用来显示现有分数的限制。各来源单独的图板还保留了 13 号同目标成片。 [共同目标成片](../../outputs/adaptive-reference-20261113/warmth-order-before-clip-final-a/shared/png/comparison.png) · [MIT 单来源图板](../../outputs/adaptive-reference-20261113/warmth-order-before-clip-final-a/mit/png/comparison.png)

同一参考拍摄状态下，16 对程序轻暖开关内的暖版按各自组都能严格排在未编辑版之上。真实作者 Mairi 的两次显影分数从 +0.05739 到 +0.17549，验证了这一对上的方向。对照 16 张程序暖版时，DAST 未编辑实拍参考有 478／480 对反序，手机有 55／64 对。两组压力参考各自要求零误报时，16 张暖版的保留数均为 0。压力参考和程序暖版来自不同拍摄条件，只说明统一阈值在所测分布下失效。

## 对下一轮的影响

暖度分数可留作同拍摄条件下的相对信号。跨场景人像还需要能从普通输入获得的第二种信息，给暖色建立可跨来源的基准。先复用已有的实际暖灯与后期暖调对照来审查可用线索，只有新线索跨来源降低未编辑参考的误染且保住暖版，才再做候选出片。独立彩色图片、真人自然度、完整视频及产品候选仍未验收。

两次正式 CPU 用时 25.56 和 25.62 秒，41 份文件逐字节一致。独立按数组差和排序复算 26 张分数表，并重核图板与 PNG 哈希。首轮只读单来源时已有结果，随后根据 EGM 复核补上同编码跨来源和共同目标，保留两轮回执。所有成片留本机。 [数值与哈希摘要](2026-12-02-warmth-order-before-clip-evidence.json)

~~~powershell
$env:PYTHONPATH='.;experimental/adaptive-reference-20261113'
$env:OPENBLAS_NUM_THREADS='2'
$base='outputs/adaptive-reference-20261113'
$a="$base/warmth-order-before-clip-final-a"
$b="$base/warmth-order-before-clip-final-b"
$python='./.tools/adaptive-env/Scripts/python.exe'
$script='experimental/adaptive-reference-20261113/probe_warmth_order_before_clip.py'
& $python $script $base $a
& $python $script $base $b
& $python $script $base $a --repeat $b
~~~

# 对齐人像暖调幅度后，整体强度无法解释青偏差距

同一目标和同一对参考中，映色课程版调至 100% 后，脸颊暖向变化接近剪映 11.9.3 的 80 预览。使用未经暖调编辑的青光参考时，映色对脸颊原色的冷向改变量为剪映预览的 2.63 倍。映色减到 40% 后，双颊的平均冷向变化接近剪映，但暖调只传到剪映预览的 41%。 [本机同帧对照](../../outputs/adaptive-reference-20261113/jianying-portrait-strength-20261207-a/暖调与偏色对照.png)

| 同帧比较 | 双颊平均冷向变化 | 双颊平均暖向变化 | 左白背景冷向变化 | 右白背景冷向变化 |
| --- | ---: | ---: | ---: | ---: |
| 剪映 80 原生预览 | 13.40 | 10.47 | 5.40 | 4.81 |
| 映色 40% 成片 | 14.46 | 4.25 | 3.78 | 1.99 |
| 映色 80% 成片 | 27.83 | 7.69 | 8.03 | 4.26 |
| 映色 100% 成片 | 35.21 | 10.26 | 9.93 | 5.07 |

表的单位为 8 位 RGB 码值。冷向变化取青光参考结果相比关闭调色时的 R−B 下降量。暖向变化取同一张参考加暖后相比青光参考的 R−B 上升量。左右颊逐区测量后求均值。剪映 80 的暖调读数和映色 100 相差 0.22，低于预先固定的 2 码值分辨线。用同一 2 码值线筛 11 个已实际导出的档位，映色 90、100 的脸颊暖调与剪映相近，两档的双颊冷向变化都明显更大。右白背景在 100% 的差距很小，左侧仍有约 4.53 码值偏差。

参考加暖后，剪映预览的左右白背景亮度分别增加 8.91、9.31 码值，映色 100% 成片分别下降 9.62、13.09。各测区未测到新增高光剪白。暖向数值接近只代表脸颊的一条颜色轴，画面明暗与完整风格仍有差异。

## 决策与适用范围

下一版需要在保住暖调的同时，减少青光参考带入脸颊和浅色物的偏色。本例也能检查加暖时的明暗方向。为该案例重新设定默认强度没有解决这一取舍。

剪映关闭调色时，窗口截图与未调色成片的四个 R−B 测区差均低于 0.90 码值，满足事前约定的 2 码值线。不同处理路径或屏幕预览随色调变化的影响仍可能存在。剪映带色彩克隆的成片导出需要会员。这是一组已使用过的开发样片，完整竞品画质结论仍需要双方同形式成片、独立样本和正式评价。 [事前协议](../../experimental/adaptive-reference-20261113/jianying-portrait-strength-protocol.md) · [上轮原生预览](2026-12-07-jianying-cross-scene-preview.md)

## 复现

用课程版的本地上传、分析及导出接口出片。分析时间保持第 1 秒，手动调色项保持默认，固定旧模型身份。用实际 MP4 解码同一时刻，0% 和两张 80% 参考均与既有成片逐像素一致。正序 96.5 秒、反序 94.6 秒。22 份 MP4、22 张 PNG 及数值报告逐字节重复。另用 Pillow 从实际输出复算 6 个肤色差值，并核对所有能对齐暖调的强度档。所有输入、输出和截图身份可按记录复核。试验过程未训练、未下载模型。原媒体和完整输出留在本机。 [逐档测区与哈希](2026-12-07-jianying-portrait-strength-evidence.json)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$course = 'C:/Users/HP/.codex/worktrees/course-cube-handoff/创新联合大作业'
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 'experimental/adaptive-reference-20261113/probe_jianying_portrait_strength.py' "$base/jianying-native-cross-scene-20261207" 'docs/research/2026-12-07-jianying-cross-scene-preview-evidence.json' $course "$base/jianying-portrait-strength-repro" --reverse
~~~

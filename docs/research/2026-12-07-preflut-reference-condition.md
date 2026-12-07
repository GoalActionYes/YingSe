# PrefLUT 的单参考测试未达到跨场景画质门槛

公开方法 PrefLUT 在两组 REPID 的整图误差低于 13 号，其中一组在未编辑态保住原色。实际开启暖调时，脸部和浅色区仍未过线。四个开发方向中，只给目标和一张普通参考为 0／4，额外给出真实参考编辑前后图也为 0／4。外部回读能准确重现其 CUBE。结束这一单参考配法的产品接入评估。 [事前协议](../../experimental/adaptive-reference-20261113/preflut-reference-condition-protocol.md) · [本机成片对照](../../outputs/adaptive-reference-20261113/preflut-reference-condition-20261207-a/comparison.png)

| 作者成片对照 | 13 号整幅误差 | PrefLUT 普通双图 | PrefLUT 参考前后 | 既有参考前后拟合 |
| --- | ---: | ---: | ---: | ---: |
| Gold 200 室内 | 11.81 | 20.47 | 21.37 | 1.09 |
| Gold 200 室外 | 12.61 | 20.34 | 19.64 | 1.61 |
| REPID 0804 | 15.20 | 14.08 | 12.66 | 0.77 |
| REPID 1831 | 9.36 | 7.96 | 8.87 | 0.58 |
| 开关、成片和增量联合通过 | 0／4 | 0／4 | 0／4 | 4／4 |

表内为有意编辑状态相对既有目标成片的 RGB8 平均绝对误差。参考、目标、作者编辑和出片基线都使用已核对的既有身份。通过项还要分别达到肤色、浅色和其它已登记区域的原有门槛。既有参考前后拟合在此处用作有已知输入变化的技术对照。 [配对重放与测区](2026-12-06-authored-reference-original-axes.md) · [完整结果](2026-12-07-preflut-reference-condition-evidence.json)

单参考在 REPID 0804 的无编辑输入上，脸部误差从 13 号的 10.22 降至 2.09，浅色区从 9.17 降至 2.69。切到同一参考的作者暖调后，外部模型的脸部与浅色区增量投影分别只有 4.0% 和 3.1%。Gold 200 室外的人像在作者开关之间，普通双图的双颊响应方向均与预期相反。四组同一图作为所有输入时，模型仍将整图改动 0.99–2.56 RGB8。工程上的同图旁路和有意风格保留应分别验证。

本次模型用一对输入，符合项目的单参考产品问题。作者的标准偏好协议使用 16 个有序对。本机跑的是作者放出的原始模型和计算函数，使用 FP32 和官方默认 0.7 门控缩放。对照中的顺序来自真实作者编辑前后或目标和参考的角色安排，没有新增用户投票。实验未读取封存独立集。 [官方输入与推理](https://github.com/LouckXu/PrefLUT/blob/91fc667abc84a32dec5b2ff15e4aca9994c3cb75/README.md#inference) · [论文](https://arxiv.org/abs/2609.34133)

## CUBE 和复验

这次单参考方法写出查询图专用的 17³ sRGB CUBE。把 REPID 0804 的实际 CUBE 用保精度的 FFmpeg 路径读回，与官方渲染函数落盘成片相比，整幅平均差 0.00000848 RGB8，最大通道差为 1。该结果只验证一份固定全局调色文件的交接。 [本机回读](../../outputs/adaptive-reference-20261113/preflut-reference-condition-20261207-a/repid-0804/ordinary-pair-authored-ffmpeg.png) · [FFmpeg 精度验证](2026-12-07-course-cube-output-quantization.md)

正反两遍各检查 55 份文件，含 20 张实际推理图、20 份 CUBE、参考、同图输入、图板、外部回读和数值报告。所有文件逐字节一致。另用 Pillow 从落盘像素复算四次同图成片和 CUBE 回读。官方实现与权重留在本机，Git 只保存项目自己的验证代码、小型数值和哈希。已知前后图依然支持既有配对拟合路径。普通双图要继续推进，仍须获得可区分现场灯色与编辑方向的参考线索，保持原独立验收流程。

按已有四个作者方向的 [本机环境](2026-12-06-authored-reference-original-axes.md#复现)设置依赖搜索路径。将官方仓库固定到协议所列提交，核对权重哈希。复跑只需官方源码和既有环境。两次使用不同输出目录。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$source = "$b/preflut-source-20261207"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_preflut_reference_condition.py" $source $b "$b/preflut-reference-condition-repro-a"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_preflut_reference_condition.py" $source $b "$b/preflut-reference-condition-repro-b" --reverse
~~~

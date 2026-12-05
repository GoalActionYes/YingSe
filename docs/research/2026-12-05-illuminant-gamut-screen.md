# 把白点和色域分开匹配，仍未同时保住原色和参考风格

在普通目标图加单张参考图的入口，分别估计两张照片的白点，将归一化后的色域匹配，再比较恢复参考白点或恢复目标白点。两臂在四组真实作者选择性编辑中均为 **0／4**，在 Gros 人像和 MIT 白墙的两组实拍换灯与暖冷对照中均为 **0／2**。保留目标白点主要更改同一映射的显色位置，未纠正本轮的误染和风格损失。 [事前协议](../../experimental/adaptive-reference-20261113/illuminant-gamut-screen-protocol.md) · [实际出片](../../outputs/adaptive-reference-20261113/illuminant-gamut-screen-20261205-a/equalizer-compare.png)

## 脸颊、浅色区与作者调色

| 目标及读数 | 13 号 | 恢复参考白点 | 恢复目标白点 |
| --- | ---: | ---: | ---: |
| 室内人像 ← 草叶，应保色区域误差 | 40.09 | 66.52 | 109.99 |
| 室内人像 ← 雪地，应保色区域误差 | 33.24 | 58.07 | 57.37 |
| 雪地 ← 草叶，应保色区域误差 | 21.77 | 26.38 | 84.86 |
| Gros 暖灯目标 ← 冷灯参考，右脸颊未编辑态误差 | 26.76 | 36.18 | 36.29 |
| 同一 Gros 右脸颊，暖风格响应 | 115.9% | 17.8% | −60.6% |
| MIT 复印室 ← 客厅第 4 灯档，右墙未编辑态误差 | 44.63 | 77.58 | 77.19 |
| 同一 MIT 右墙，暖风格响应 | 36.2% | 46.9% | −9.4% |

误差单位为 RGB8 MAE，既有上限为 3。风格响应是两份普通参考按编辑开关分别出片，其差沿原生预期变化的投影，门槛为 75% 至 125%。草叶参考容易将整幅室内图或雪地压成黄绿色，恢复目标白点后仍发生强烈误染。雪地参考的白点在作者开关之间基本重合，只能说明本轮白点估算对该场景的这项编辑不敏感。它不能说明选择性调色不存在。

## 实现和求解边界

原论文将白点归一化、明暗匹配和色域旋转／缩放分开。实验使用固定提交的 MIT 许可 Python 复现辅助实现，保留原有 BFGS 设置、八份源文件和许可只在本机。由于原实现的凸包索引、饱和掩膜和梯度零分母问题，桥接以零起点顶点、0–1 输入的饱和边掩膜及明确的零分母行为处理。两臂共用这些修正以及同一次色域求解。长边 192 的估计与原尺寸明暗残差回写也属于桥接设计。 [Nguyen 等人的原论文](https://doi.org/10.1111/cgf.12500) · [固定 Python 实现及许可](https://github.com/DerrickXuNu/Illuminant-Aware-Gamut-Based-Color-Transfer/tree/0010bd73c59890b5e3a5f892f77fe1887dbf2b34)

20 次实际色域拟合均返回 BFGS 精度警告，3 次至少有一个色度轴的幅度为负。保留下来的都是本机该桥接的成片和反例，不能据此宣称论文求解被完整复现或该算法族被排除。正序和反序分别为 59.55、57.14 秒，41 张 PNG 与总报告的 SHA-256 一致。独立复算 376 项区域读数和 164 项有效投影。五份实际目标的同图验证逐像素保持，合成灰阶退回原色，既有工作台 4 项测试通过。 [完整读数和哈希](2026-12-05-illuminant-gamut-screen-evidence.json)

停止扩大这一固定 Python 全图色域流程的筛查。白点恢复只能控制整个画面的投影，不能直接指出像蓝衣这类需要改色的位置。后续换路线时，应先提供能区分参考照明与有意编辑的新增信号，并验证其在原色保护和局部风格上的真实作用。现有程序、正式独立评估及视频未进入本轮。

## 本机复现

从仓库根目录沿用[原作者对照的环境配置](2026-12-05-darktable-author-color-equalizer.md)。先按脚本所列 Git blob 验证第三方八份文件，合计 15,329 字节。输出使用两个空路径。完整素材、成片和第三方源码留本机。

~~~powershell
$r = 'experimental/adaptive-reference-20261113'
$b = 'outputs/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
$upstream = "$b/illuminant-gamut-source-20261205"
& $py -X utf8 "$r/probe_illuminant_gamut_screen.py" $b $upstream "$b/illuminant-gamut-screen-repro-a"
& $py -X utf8 "$r/probe_illuminant_gamut_screen.py" $b $upstream "$b/illuminant-gamut-screen-repro-b" --reverse
& $py -X utf8 -m unittest discover -s $r -p 'test_warmth_development_workbench.py'
~~~

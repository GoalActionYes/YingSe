# 缺少参考色时，独立明暗曲线改善了一致性，仍会损失有效颜色

从真实参考前后图直接拟合单调的亮度曲线。目标有足够相近的参考色时沿用原三次拟合，距离较大时转向保留目标色度的亮度出片。真实湖景的两种来源版本造成的脸部差异明显下降，但这条固定的混合规则在六个已有作者目标成片的方向中只保住原四个通过项中的三个，两组 Film Stock 均未达标。结束按颜色距离固定切换的方案。 [事前协议](../../experimental/adaptive-reference-20261113/paired-tone-support-protocol.md) · [数值与版本身份](2026-12-05-paired-tone-support-evidence.json)

## 已登记明暗编辑的实图

湖景的公开清单包含曝光、阴影、高光等六项明暗操作。沿用上一轮配准好的同源早期照片、编辑前预览及一致的当前编辑图。使用同一目标、原尺寸和 80% 强度。只比较两份参考来源下的实际输出，目标并无作者标准成片，也没有用于证明签名验证通过。 [来源与上一轮结果](2026-12-05-contentauth-real-edit.md)

| 目标和测区 | 两份三次出片差 | 只借独立明暗 | 按颜色支持混合 |
| --- | ---: | ---: | ---: |
| Gros 脸部 | 11.20 | 1.06 | 1.22 |
| Gros 亮中性色 | 1.02 | 0.36 | 0.98 |
| Linus 脸部 | 4.64 | 0.84 | 2.47 |
| Linus 亮中性色 | 1.26 | 0.89 | 1.25 |

表中数值为前图与预览两份重放的 RGB8 平均绝对差，原一致性门槛为 1。纯明暗臂在六个测区有五个达到一致性线。Gros 脸部的两份亮度中位变化约为 −14 和 −15 个码值，说明一致性改善时仍有实际的压暗变化。它不能独立证明压暗幅度正确。保留全色拟合的近邻混合在 Gros 脸部仍差 1.22，Linus 脸部差 2.47。 [本机湖景跨场景出片](../../outputs/adaptive-reference-20261113/paired-tone-support-20261205-b/lake-compare.png)

## 真实作者成片的回归与失败

原三次配对拟合通过 4／6。统一减半和全亮度各通过 0／6。颜色支持混合保住 Gold 200 室内及 REPID 两组，共 3／6。Gold 200 室外人像左颊误差由 1.99 升到 3.38 RGB8，超过 3。白砖墙人像的脸部误差由 26.18 降到 20.29，白墙自身仍差 19.90。暗场浅衣袖仍差 26.10。两组 Film Stock 没有新增完整通过。 [本机全部六组出片](../../outputs/adaptive-reference-20261113/paired-tone-support-20261205-b/author-compare.png)

本轮从参考编辑差值学习明暗，避免直接沿用 13 号已有的亮度估计。它支持在确知编辑主要是明暗时单独验证色度保护。最近 RGB 距离无法决定原有色彩变化是否有意，按距离普遍收敛到明暗会改变本来正确的局部结果。保留实图作为后续测试的正反对照。普通双图没有参考前图时仍须独立验证意图判断、肤色、白墙和色彩迁移。 [原 13 号亮度保色反例](2026-12-01-portrait-intent-scope.md) · [此前同色重放的边界](2026-12-05-shared-rgb-author-replay.md)

## 复现

两遍分别约 37.8 和 38.2 秒。合成检查覆盖曲线单调、同图逐像素保持和灰阶输出。连续图像中的亮度通过已有色域处理合成，遇到范围不足时约束色度。复用现有环境，无训练。在两个新目录中执行正序及反序。实图和完整候选 PNG 留本机。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;$b/reference-signed-parent-source/site;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_paired_tone_support.py" $b "$b/paired-tone-support-repro-a"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_paired_tone_support.py" $b "$b/paired-tone-support-repro-b" --reverse
~~~

正序和反序的 30 个文件逐字节一致。独立从落盘 PNG 重算 78 项作者成片区域误差和 12 项湖景出片区域误差，并核对两套参考身份、曲线单调及候选哈希。已有工作台和同色支持的 8 项测试通过。

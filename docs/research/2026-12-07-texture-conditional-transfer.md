# 用灰度结构纹理直接估计跨场景区域颜色

过去的分箱和高斯颜色密度从参考全图配色，能把背景与现场光一起带进脸颊。较早的纹理旁证只限制已有 13 号的色度输出，仍缺新的区域调整。此次复用 Arbelot 等人的思路，根据目标和参考的局部纹理统计直接生成新的色彩映射，在固定的条件下检验“局部统计本身能否避免不同内容之间的误配”。 [论文第 5 节](https://diglib.eg.org/bitstream/handle/10.2312/exp20161060/021-032.pdf#page=6) · [旧纹理旁证](2026-11-18-texture-matched-neutral.md) · [最近全图密度实测](2026-12-07-gmm-l2-cross-scene.md)

- 两张图都输入显示 sRGB。本项目实现以灰度梯度的多尺度结构张量特征、同一个高斯距离权重、Lab 的局部均值与标准差产生逐位置变换。只比较使用结构纹理或全图均匀权重这一个条件。目标亮度、纹理和参考统计全部由输入决定。两臂使用相同的已登记 Lab 解码、标准差底限、增益边界和成片混合。如果参考中匹配样本支持量低于 1%，该位置使用原色。没有对照片另选配置。此实现采用固定轻量多尺度描述子，未复用论文中的完整优化和滤波。
- 仍以 Gold 200 两方向、REPID 0804 和 1831 作真实作者开关。三类比较是历史 13 号、均匀权重以及纹理加权，两种新方法同用 80% 强度。每区绝对误差 ≤3 RGB8，有意变化投影 75%–125%，至少 3／4 作者方向完整通过且没有新增严重回退才进入候选。原已知参考前后重放为离线正控。合成纹理特征检查和同图保持用于核对实现。
- 同一剪映真人开发样片用两个已登记参考，各臂满强度。脸颊暖调相对 10.47 RGB8 在 ±2 内，青偏至多为映色满强度 35.21 的 75%，浅背景青偏均不增大，高光裁切新增不超过一个百分点。S24 两份共同候选参考另外检查与两个期望的误差，记录有歧义条件下的成片行为，不将其当为无歧义的必过项。
- 使用现有 Python、OpenCV 和 SciPy。计算固定 224 分析边长与取样格，不下载权重，单遍预算 180 秒。先在正反序核对已保存成片与数值。如果实际纹理近邻仍把不相关的颜色搬进目标，或有意变化不能传过来，结束静态结构纹理的这项配置，保留失败样片。

## 实测结果

四组已用作者对照里，13 号、均匀拟合、纹理拟合均为 0／4，已知调色前后重放为 4／4。纹理拟合在 Gold 室内的中性色原样误差从均匀拟合的 9.41 降到 3.57 RGB8，仍高于 3 的门槛。Gold 雕像有意调色的中性色误差从 13.38 增到 44.28。两组 REPID 的脸部有意调色误差也都高于原 13 号。 [完整作者并排图](../../outputs/adaptive-reference-20261113/texture-conditional-transfer-20261207-forward/authors.png) · [数值摘要](2026-12-07-texture-conditional-transfer-evidence.json)

| 真人测试 | 脸颊冷向 | 脸颊暖向 | 左、右浅背景在青光下的变化 |
| --- | ---: | ---: | ---: |
| 剪映 80 档原生预览 | 13.40 | 10.47 | 5.40、4.81 |
| 映色 100% 成片 | 35.21 | 10.26 | 9.93、5.07 |
| 均匀拟合实验 | 39.54 | 15.61 | 6.94、5.50 |
| 纹理拟合实验 | 9.99 | 7.38 | 9.91、4.43 |

人像纹理实验的冷向均值下降，但暖调低于门槛，两颊差异也被均值盖住。左颊未发生变化，右颊冷向变化 19.98、亮度升高 22.25 RGB8，浅背景右侧亮度升高 30.96。匹配只覆盖约 63%–64% 的目标分析格，轮廓周围和衣服出现明显亮斑。S24 0108 的右侧浅背景误差也扩大：纹理臂离两份期望分别约 95.12／94.17 RGB8，课程候选约为 32.18／31.22。0040 同样恶化。结束这套固定纹理配置，保留全部反例，课程软件不接入此方法。数据用于开发判断。 [真人实验并排图](../../outputs/adaptive-reference-20261113/texture-conditional-transfer-20261207-forward/portrait.png) · [S24 实验并排图](../../outputs/adaptive-reference-20261113/texture-conditional-transfer-20261207-forward/ambiguity.png) · [原生剪映对照](2026-12-07-current-course-vs-jianying.md)

## 复验

正反顺序分别用时 12.38 和 12.41 秒。两次回执和 27 份 PNG 逐字节一致。从保存的输出独立重算 32 个测量值，与回执一致。回执 SHA-256 为 `1ec03aff93c16911cc8e4df0a580cb65331c94628b07872722815b30847a099a`。

在研究工作树使用已有环境和本机素材。脚本只需要目标、参考两图做预测。作者真值和区域标记只参与离线评分。使用上一轮 S24 的前向回执来定位固定输入。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$runtime = 'C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1205-1369-0_26.1205.1369.0_x64__3k8sg7r9htsxt/dependencies/python/Lib/site-packages'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages;$runtime"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$probe = 'experimental/adaptive-reference-20261113/probe_texture_conditional_transfer.py'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 -u $probe $b "$b/texture-conditional-repro-$stamp-forward"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 -u $probe $b "$b/texture-conditional-repro-$stamp-reverse" --reverse
~~~

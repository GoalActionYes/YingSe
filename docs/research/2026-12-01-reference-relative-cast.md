# 脸与背景的相对色比未能跨人物稳定估计拍摄偏色

前一轮发现同一轻暖调在 13 号的肤色输出上忽强忽弱。本轮尝试用一张参考中的脸部和亮背景的相对色比估计拍摄色度变化，再校正参考。亮背景由现有分割与亮度范围自动选出。拟合只用未编辑照片，每次整组留出一个参与者。另以两组 Clemons 的拟合测试不同采集档案的三组 Gros 实拍。人工区域、目标图和目标真值均未进入这一读数。 [事前协议](../../experimental/adaptive-reference-20261113/reference-relative-cast-protocol.md) · [动机与实际成片](2026-12-01-clemons-frontal-warmth.md)

## 已观测到的作用范围

| 留出的拍摄组 | 脸部色比跨度，原图 → 校正 | 亮背景色比跨度，原图 → 校正 | 达到校正上限的未编辑状态 |
| --- | ---: | ---: | ---: |
| Clemons 09 | 0.640 → 0.605 | 0.277 → 0.255 | 5／5 |
| Clemons 10 | 0.464 → 0.465 | 0.231 → 0.230 | 5／5 |
| Gros 2 | 0.893 → 0.803 | 0.144 → 0.066 | 1／2 |
| Gros 3 | 0.898 → 0.659 | 0.179 → 0.060 | 1／2 |
| Gros 4 | 0.940 → 0.789 | 0.155 → 0.023 | 1／2 |

跨度是各组的实际拍摄状态之间，脸与背景各自的二维对数色比中位数最大距离。Gros 三组两区均缩小，亮背景的下降幅度约为 54%–85%。同一采集档案内留出的人物收效更少。09 的肤色和亮背景分别只缩小 5.5% 和 8.0%，低于事前线 15%。10 的全部状态收到同一组到达限幅的校正值，颜色跨度几乎未变。复算拟合中心和各状态的未限幅预测，确认不是原输入读成同一张。当前推断对未见参考的两区相对颜色不够稳定。 [完整数值与身份](2026-12-01-reference-relative-cast-evidence.json)

固定区域的合成控制中，统一 RGB 增益改变了背景的绝对颜色，相对色比仍相同。在真实照片里，即使此方法缩小颜色跨度，亮背景也未必是已知中性色。这只能说明两处受光和成像变化给了一个经验线索。它无法判定相同的全局色偏究竟来自现场还是编辑。 [旧衣物对照的输入条件](2026-11-20-gros-garment-capture-cue.md)

## 有意暖调与推进决定

十组程序轻暖调的校正差均在 0.015 以内，保存下来的脸部暖调投影为 98.1%–101.3%。在真实作者 Mairi 的一对显影里，共同脸区有 12,034 个像素，亮背景缺少支持，两张输入均回到原图。作者暖调项目按缺测记，保留暖调并未经过有效校正验证。EGM 审查要求在共同像素上验证实际暖差，并将缺测排除在通过项之外。

两个主要留出折和真实作者覆盖未达到联合门槛，结束这个固定估计器。原尺寸校正参考给出一个限制，即对未见人物，按训练原点推算的修正可能把不同拍摄状态推到同一个上限。直接放宽限幅会扩大无依据的校正。后续仅在取得能区分人物、材质本色和受光差的校准证据时重开。现有五状态对照和真实作者暖调继续作为候选的开发检验。

## 核验与复现

两遍耗时约 36.72 秒和 30.46 秒，共 57 个文件逐字节一致。独立重读 28 张候选参考和选区，复算分区色比、岭拟合、限幅和跨度，以及 11 组真实或程序暖调开关的投影。参考图和分割输出留本机。本轮只跑到参考预处理的准入检查，彩色工作台、独立图片、人评和视频尚无新通过结果。 [预检脚本](../../experimental/adaptive-reference-20261113/probe_reference_relative_cast.py)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = 'experimental/adaptive-reference-20261113;experimental/skin-protection-20261019/runtime/Lib/site-packages'
$env:OPENBLAS_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_reference_relative_cast.py $base "$base/reference-relative-cast-replay-a"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_reference_relative_cast.py $base "$base/reference-relative-cast-replay-b"
~~~

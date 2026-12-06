# 两组公开真人补光成片进入开发回归

课程版在同一目标上复跑六张公开补光参考。使用同样的 5600 K 预设白平衡拍摄的参考仅换灯具，目标灰背景和人脸均随之变化。参考使用摄影师有意加暖的补光后，目标两颊红通道分别增加 17、18，两个浅背景区域的绿、蓝通道也同时下降。由此可以同时检查风格是否传到脸，以及背景是否被额外染色。 [事前协议](../../experimental/adaptive-reference-20261113/published-led-capture-protocol.md) · [本机实际出片](../../outputs/adaptive-reference-20261113/published-led-capture-20261207-b/comparison.png)

## 对照结果

| 参考变化 | 目标左颊 | 目标右颊 | 目标左浅背景 | 目标右浅背景 |
| --- | --- | --- | --- | --- |
| Lupo → Lupo Soft | [6，4，−1] | [6，4，−2] | [5，2，−4] | [4，1，−5] |
| Lupo → Luxli | [3，−1，−4] | [3，−2，−5] | [2，−3，−6] | [2，−3，−6] |
| Lupo → Gemini | [5，3，−4] | [4，2，−5] | [4，0，−7] | [2，0，−7] |
| Rosco 白光 → 摄影师取样补光 | [17，1，−1] | [18，1，−1] | [1，−9，−8] | [5，−7，−5] |

数值是固定区域内逐像素 RGB8 差分的通道中位数。课程版在同一目标上固定 80% 强度，微调保持默认。前三行以文章中的 Lupo 为参照。Rosco 使用另一位摄影师的同一张公开拼图中两次布光的裁片，比较的是现场有意选择的风格。

## 素材准入和后续决策

Newsshooter 作者说明固定了相机的曝光设置，包括 ISO 和快门，并说明各灯具的光束和扩散程度不同。实测三组灯具对照的脸部梯度相似度为 0.769、0.450、0.537，均未达到 0.90。色卡也随手持姿势改变位置。Lupo Soft 和 Gemini 的静止浅背景可通过局部配准，Luxli 未过线。Rosco 裁片脸部相似度为 0.235，明暗、姿态和有效构图也有变化。两处发布图都没有同灯复拍。这些样张可验证换参考时会出现哪些实际退化，尚不足以量出只换灯的像素级真值。 [Newsshooter 灯具与拍摄说明](https://www.newsshooter.com/2020/06/30/lupo-superpanel-full-color-30-review-2/#Skin_Tones) · [Rosco 拍摄与取色说明](https://spectrum.rosco.com/how-to-create-custom-skin-tone-lighting-with-the-mymix-app-dmg-lights)

灯具样张中的同一块白布还能随灯具出现不同方向的通道变化。下一批真值继续保留同灯复拍和登记区，并把拍摄时有意选择的暖色与同一原片的数字后期分别记入采集记录。现有两组可留作不同内容的额外开发回归。封存素材、独立人评和视频验收仍沿用原要求。 [固定机位的 A/B/A2 工具及耗时](2026-12-06-screen-light-capture.md) · [独立验收要求](2026-12-06-current-release-audit.md)

## 复验

六份发布 JPEG 合计 248,270 字节，均无可读 EXIF，解码按未带配置的 sRGB 图像处理。下列复跑使用这些文件，按链接名保存到源目录。首次调用显式拒绝了误从研究树加载的工作台构造函数。将研究辅助模块延迟导入，并核对实际加载的工作台和图像模块都在课程候选工作树内后，两次实际导出生成的 14 张 PNG 及结构化回执完全一致。用 Pillow 从落盘 PNG 独立复算 16 个区域向量，全部相同。同图导出逐像素保持。完整媒体保留本机。 [数值、源图与成片哈希](2026-12-07-published-led-capture-evidence.json)

- [rosco-nye.jpg](https://spectrum.rosco.com/hs-fs/hubfs/DMG%20Skin%20Tone%20blog%20Nye%20two%20temps.jpg?height=800&name=DMG+Skin+Tone+blog+Nye+two+temps.jpg&width=1200)
- [rosco-alice.jpg](https://spectrum.rosco.com/hs-fs/hubfs/2%20DMG%20Skin%20Tones%20Blog%20Alice%20capture%20progression%20copy.jpg?height=433&name=2+DMG+Skin+Tones+Blog+Alice+capture+progression+copy.jpg&width=662)
- [lupo.jpg](https://media.newsshooter.com/wp-content/uploads/2020/05/DSC_7698_01-740x493.jpg)
- [lupo-soft.jpg](https://media.newsshooter.com/wp-content/uploads/2020/05/DSC_7692_01-740x493.jpg)
- [luxli.jpg](https://media.newsshooter.com/wp-content/uploads/2020/05/DSC_7689_01-1-740x493.jpg)
- [gemini.jpg](https://media.newsshooter.com/wp-content/uploads/2020/05/DSC_7705_01-1-740x493.jpg)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$runtime = 'C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1205-1369-0_26.1205.1369.0_x64__3k8sg7r9htsxt/dependencies/python/Lib/site-packages'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages;$runtime"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
$course = 'C:/Users/HP/.codex/worktrees/course-png-cicp/创新联合大作业'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_published_led_capture.py" "$b/rosco-newsshooter-intake-20261207" "$b/jianying-native-cross-scene-20261207/target-original.png" $course "$b/published-led-capture-new-a"
& $py -X utf8 "$r/probe_published_led_capture.py" "$b/rosco-newsshooter-intake-20261207" "$b/jianying-native-cross-scene-20261207/target-original.png" $course "$b/published-led-capture-new-b" --reverse
~~~

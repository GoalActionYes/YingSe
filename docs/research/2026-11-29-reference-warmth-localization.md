# 单张参考的暖色峰无法可靠定位局部调色

前一轮给定编辑位置时，可以用参考图估计局部暖色并重放到目标。直接从成片扣偏则削弱了本来正确的全图风格。本轮先回到参考图，验证一块颜色在多个尺度上比周围更暖，能否提示这块区域经过局部调色。四张暖墙都没有找准，两种读法也都把全部 22 张未编辑参考及 6 张 Film B 全局预设识别成局部编辑。因此结束这套固定暖色峰读法，未进入目标重放。[已知位置的重放](2026-11-25-paired-wall-warmth-coordinate.md) · [成片扣偏实测](2026-11-29-grade-drift-removal.md)

## 如何验证

同一批 44 张参考分别用单尺度和多尺度分析。每次计算只读一张缩图的 Lab 色度，在候选区域内估计改色方向。覆盖两个浅墙来源、三个人像、三组 FAU 彩灯对照及三个人像的 Film B，每组保留两种实拍灯光。先保存每张图的两个预测掩膜和哈希回执，再打开同灯编辑对照，用编辑前后实际发生变化的像素检查位置和方向。主要门槛是峰值落入核心、交并比至少 0.30、方向余弦至少 0.90。每种局部正例联合通过至少 75%，未编辑参考和 Film B 局部误报各不超过 25%。[事前协议及 EGM 补充](../../experimental/adaptive-reference-20261113/reference-warmth-localization-protocol.md)

| 固定检查 | 单尺度 | 多尺度 |
| --- | ---: | ---: |
| 暖墙找准位置和方向 | 0／4 | 0／4 |
| 暖肤找准位置和方向 | 2／6 | 4／6 |
| FAU 局部暖色找准位置和方向 | 4／6 | 5／6 |
| 未编辑参考误报为局部调色 | 22／22 | 22／22 |
| Film B 全图风格误报为局部调色 | 6／6 | 6／6 |

全部 16 个局部开关对都有足够的已知测区。多尺度新增 3 张找准的参考，原先找准的参考均保持。四套整体门槛全部未通过，四张暖墙的预测范围与编辑核心交并比均为 0。图板上绿色标出离线已知编辑范围，橙色标出预测范围。[暖墙反例](../../outputs/adaptive-reference-20261113/reference-warmth-localization-b/wall-beyond_rgb-warm.png) · [暖肤对照](../../outputs/adaptive-reference-20261113/reference-warmth-localization-b/skin-2-cold.png) · [Film B 误报](../../outputs/adaptive-reference-20261113/reference-warmth-localization-b/film-02-cold.png) · [完整数值与哈希](2026-11-29-reference-warmth-localization-evidence.json)

## EGM 复核定位为何失败

首轮之后按 EGM 建议，把同灯编辑的真实前后差单独送入原滤波器。仍用同一套尺度与定位门槛，多尺度在暖墙 4／4、暖肤 6／6 及 FAU 6／6 都找准了位置和方向。四个暖墙的交并比为 0.8073–0.8340。实际编辑在这些尺度上有可测的形状。只给一张参考时，画面中原有的颜色起伏足以盖过这条线索。配对读数只用于定位成因，产品输入仍是普通参考图与目标图。[配对诊断数值](2026-11-29-reference-warmth-localization-evidence.json)

另将 FAU 两档关闭态的真实换灯差单独送入滤波器。狮子与杯子的部分暖色方向投影超过各自编辑量，但六个条件的灯光暖峰提议与编辑核心交并比均为 0。这批材料可以检查明显的彩灯误报；同位置、同方向且强度相近的换灯与编辑仍需更严格的对照。优先找有原件和可核验编辑历史的开关素材，依据记录先判断能否补足这一条件。按现有预检，找到一组资料后的方向、重合和幅度测量预计 30–60 分钟。数据核验前不安排训练。后续单图方法仍须共同通过暖墙、暖肤、无人物浅墙与完整 Film B 的成片检查。[反向浅墙与成片检查](2026-11-29-gros-skin-wall-cross-control.md)

提交前的 FAU 压力检查完成后，再按相同标准复核已有 MIT、Beyond RGB 和 Gros 的换灯关闭态。将「暖灯关闭减冷灯关闭」的 Lab 色度差送入同一滤波器，在真实编辑核心内计算沿编辑方向的中位投影。10 个条件的投影为各自编辑量的 0.8650–1.3035 倍，但四张墙的灯光暖峰与编辑核心交并比仍为 0。Gros 三人最高分别为 0、0.0036 和 0.1340。10 个条件也均未达到同位置压力线。既有材料已经能模拟相近的测区色偏，新增对照要让现场光的主要暖斑本身也与编辑区重合。

## 复现与核验

脚本首轮约 11 秒，两次带配对诊断的复跑约 10 秒和 8 秒。后两遍的 88 张预测掩膜、22 张图板和 2 份 JSON 共 112 份文件逐字节一致。三遍的预测回执一致。审计确认首次进行配对评分前已经写完掩膜与回执。用 SciPy 的镜像边界独立复算全部 88 张掩膜与峰位，并核对 16 对局部编辑的 32 个开关差峰位。合成控制检查了已知暖斑定位、常色图无提议与统一色度偏置不改变滤波差。所有结果用于开发。独立画质、真人评价、产品回归与完整视频验收仍待合格候选。

从项目根复用既有本机图像与依赖，指定尚未存在的输出目录。原始图片和输出图板保留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl"
$env:OPENBLAS_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_reference_warmth_localization.py $base "$base/reference-warmth-localization-new"
~~~

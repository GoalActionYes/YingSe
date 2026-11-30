# 按相邻色块迁移颜色关系，暖墙和肤色仍未达到开发门槛

本轮只给目标与参考两张普通图片，从相互对应的色块中估计目标应该产生的颜色变化。加入相邻色块之间的颜色关系后，56 张跨图状态的实际成片发生变化，但候选仍是暖墙 0／2、暖肤 0／6、Film B 0／6。无人浅墙的 6 个组合通过，按绝对颜色调色和整体减弱 13 号也都通过。结果未达到进入产品候选的条件。[事前协议](../../experimental/adaptive-reference-20261113/paired-patch-color-relations-protocol.md) · [数值、样本和哈希](2026-11-30-paired-patch-color-relations-evidence.json)

## 改了什么

此前逐像素放大 1.3 或 13 号的原有方向仍漏掉暖墙。本轮用对应色块计算新的像素颜色变化。从目标原图出发，复用本机冻结的 DINOv2，在 24×24 缩图色块上计算最近对应和置信度。目标中四连通邻接的一对色块，须各有有效对应，且在参考中对应到两个不同、距离至多两格的块。两臂使用相同的匹配、邻接、强度和渲染。绝对颜色对照对邻接两块的改色量差加惩罚。关系候选让邻接改色量差追随参考和目标的相对色差。预测只使用当前两图，目标预期成片及分区测量由原评分器在候选图和回执保存后读入。[旧颜色方向的离线验证](2026-11-30-target-anchored-response-gain.md) · [旧色块匹配验证](2026-11-29-partial-semantic-color.md)

## 实际成片

| 组合 | 原 13 号 | 绝对颜色对照 | 相邻关系候选 | 整体减弱对照 |
| --- | ---: | ---: | ---: | ---: |
| 无人物浅墙 | 0／6 | 6／6 | 6／6 | 6／6 |
| 有意暖墙 | 0／2 | 0／2 | 0／2 | 0／2 |
| 有意暖肤 | 0／6 | 0／6 | 0／6 | 0／6 |
| 全图 Film B | 0／6 | 0／6 | 0／6 | 0／6 |
| 同图逐像素保持 | 8／8 | 8／8 | 8／8 | 8／8 |

- **MIT 暖墙。** 13 号两档关闭编辑的左墙偏差为 12.83／15.68 RGB8，关系臂减至 2.23／2.77。绝对颜色对照也达到 2.23／2.76。每个参考状态只有 5–8 对相邻块符合条件，关系项没有恢复有意暖色，两档的风格投影均为负。[MIT 对照图](../../outputs/adaptive-reference-20261113/paired-patch-color-relations-a/comparison/wall/mit/comparison.png)
- **Beyond RGB 暖墙。** 每状态已有 432–470 对有效相邻色块。关系臂的左墙偏差为 26.31／15.60 RGB8，比绝对对照的 24.29／14.49 更大，预期暖色只传递约 1.09%／2.05%。因此两组暖墙出现不同失败，增加边数本身不足以解决。即使仅比较左墙风格投影，两组也未新增合格方向。[Beyond RGB 对照图](../../outputs/adaptive-reference-20261113/paired-patch-color-relations-a/comparison/wall/beyond_rgb/comparison.png)
- **暖肤与 Film B。** Gros 2 从 3 取参考的暖灯左颊，暖色从绝对对照的 72.43% 提到 80.08%，但同档底色偏差为 20.05 RGB8，开启编辑时跨灯差为 15.04。复核确认，暖灯下另有两处脸颊保住了规定的方向和幅度，三处均未取得完整组合通过。相对原 13 号，Film B 的 24 个分项改善，另有 24 个原有通过项退化。[左颊对照图](../../outputs/adaptive-reference-20261113/paired-patch-color-relations-a/comparison/skin/2-from-3/comparison.png) · [Film B 对照图](../../outputs/adaptive-reference-20261113/paired-patch-color-relations-a/comparison/film/01-from-02/comparison.png)

无人浅墙的 24 个状态没有满足条件的邻接关系，关系和绝对颜色成片逐像素相同。它们都对原图做了小改动，六组仍满足既定保色门槛。整体减弱以全图 RGB8 变化 RMS 接近候选为目标，幅度上限为原 13 号。33／80 个状态中候选改动更大，只能保留 13 号原幅度。可匹配的状态还存在整数像素取整误差，不能把所有比较都视为严格等幅。

## EGM 复核和取舍

设已有点对应给出的改色量为 `d`，点权重为 `W`，邻接矩阵项为 `L`。两臂求解同一个 `W + 0.40 I + L`。关系臂仅在右端增加 `L d`，从同一组对应色差重新分配空间变化。它能生成与 13 号不同的颜色变化，也能精确抵消该关系项中的共同常量偏移。绝对项仍会保留共同偏移。两臂的加权平均增量在低分辨率求解时一致，复核确认每个连通部分都具备这条加权均值约束。经导向放大、限域和取整后没有要求像素平均一致。相邻条件只约束位置接近，当前证据未确认这些块代表相同材质或相同编辑意图。

结束按这组固定相邻关系直接迁移颜色的路线。现有反例要求后续候选用额外可核验的对应证据计算改色，而不能把多配对或增强关系项本身当作画质进展。当前还没有达到开发门槛的普通两图产品候选。独立画质、真人审美评价、手动功能、视频稳定及完整视频时间仍按既定要求验收。普通 CUBE 只能表达全局查表，这一试验的变化也依赖像素位置。

## 复现

复跑机器时间为 82.19 秒，两次各 372 张 PNG 与两份 JSON，共 374 个文件逐字节一致。独立重读 80 个状态的 PNG，核对原 13 号身份、大小、同图、候选差值、端点以及整体减弱的实际输出。现有色块和工作台评分共 11 项自动测试通过。无训练、无新依赖。照片、权重和工作台数据保留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
$env:USE_TF = '0'
$env:HF_HUB_OFFLINE = '1'
$launch = 'from transformers import Dinov2Model; import runpy,sys; runpy.run_path(sys.argv.pop(1),run_name="__main__")'
& ./.tools/vision-advisor-env/Scripts/python.exe -c $launch experimental/adaptive-reference-20261113/probe_paired_patch_color_relations.py $base "$base/paired-patch-color-relations-new"
~~~

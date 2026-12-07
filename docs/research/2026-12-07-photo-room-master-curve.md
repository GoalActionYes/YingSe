# 全局亮度曲线解释了 Photo Room 对中性参考的压暗

在两组中性参考中，把 Photo Room 的全局亮度曲线换成恒等、让后续颜色步骤重新估计，消除了约 94% 和 98% 的整图亮度偏移。第二组跨景人像的冷偏还有小幅降低，但第一组冷偏回升。两份有意暖调成片只保留了约 41% 和 35% 的预期变化。直接禁用曲线未通过既有开发门槛。 [本机中性参考与作者成片](../../outputs/adaptive-reference-20261113/photo-room-master-curve-20261207-a/cave-author-chart.png) · [前一轮外部基线](2026-12-07-photo-room-match-baseline.md)

## 为什么在拟合开始时关闭曲线

Photo Room 先按全图亮度分布估计一条曲线，再根据应用该曲线后的图像估计分通道曲线、饱和度和明暗色轮。直接从已拟合成片拿掉全局曲线，会保留在另一张中间图上估计的颜色参数。本轮在估计开始时仅替换主曲线结点，后续步骤和已有强度合成照常运行。对照固定上一轮的输入及逐档门槛，原版 18 张满强度输出先逐像素复现。目标答案和测区只用于评分。 [事前协议](../../experimental/adaptive-reference-20261113/photo-room-master-curve-protocol.md) · [上游固定版本](https://github.com/Hiemenz/photo-room/blob/f78507c1011648337af6ec97c66e90bb4e9331f1/matchlook.py)

## 发生了什么

| CAVE 中性参考，80% | 原片平均亮度 | 映色研究版 | 原版 Photo Room | 主曲线恒等 |
| --- | ---: | ---: | ---: | ---: |
| 人像一 | 170.85 | 111.80 | 62.84 | 173.02 |
| 人像二 | 155.57 | 112.17 | 61.52 | 161.13 |

平均亮度是编码 RGB8 的加权均值，用于说明画面变亮或变暗。人像一整图 RGB 平均绝对差由 109.47 降至 4.23，人像二由 96.70 降至 18.33。剩余颜色误差仍超门槛。用真正新增暖调的参考时，两组的脸颊幅度分别偏弱和过强，说明去除整图亮度偏移之后，局部调色仍可能错。 [逐区数据及图像身份](2026-12-07-photo-room-master-curve-evidence.json)

- 两组剪映人像仍无共同通过的强度。在每组最接近剪映暖调的档位，第一组改动前后脸颊冷向为 14.83、19.23，第二组为 17.35、16.13。原生剪映分别为 13.40、9.02。 [本机人像并排图](../../outputs/adaptive-reference-20261113/photo-room-master-curve-20261207-a/portrait-comparison.png)
- 两个实际作者暖调方向原版都约为预期幅度的 107%，改动后变为 40.9%、35.3%。脸部成片误差由 13.54／11.69 增为 18.02／15.32 RGB8。 [作者测量及限制](2026-12-07-photo-room-master-curve-evidence.json)
- 三张同图输出逐像素保持。暖色块参考误差从 4.18 变为 4.09 RGB8，映色课程成片仍为 1.62。 [色块原始对照](2026-12-07-current-course-vs-jianying.md)

关闭全局曲线能解释并缓解这两组的压暗。作者暖调的退化表明，在这条算法里，亮度估计会影响后续颜色估计，固定绕过无法兼顾风格和原画面。结束固定禁用方案，保留可见收益及全部反例。试验覆盖开发静态素材，独立自然度、运动视频和导出不据此验收。

## 复现

正反序分别用时 19.59 秒和 19.89 秒。两遍 34 张 PNG 与数值回执逐字节相同。另从保存的图像复算 CAVE 中性亮度、两组人物暖冷读数和色块误差，核验同图像素及上游主曲线结点。使用[原 Photo Room 研究环境与素材](2026-12-07-photo-room-match-baseline.md#复现)，输出目录需为新目录。

~~~powershell
$parent = "$b/photo-room-match-baseline-20261207-a"
& $py -X utf8 "$r/probe_photo_room_master_curve.py" $b $vendor $parent "$b/photo-room-master-curve-$stamp-a"
& $py -X utf8 "$r/probe_photo_room_master_curve.py" $b $vendor $parent "$b/photo-room-master-curve-$stamp-b" --reverse
~~~

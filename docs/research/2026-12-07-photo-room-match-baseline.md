# Photo Room 参考匹配与映色、剪映的画面对照

第一组人像中，开源 Photo Room 在传入接近的暖调时，把双颊冷偏由映色研究基线的 35.37 降至 14.83，接近剪映原生预览的 13.40。第二组只从 18.06 降至 17.35，剪映为 9.02。外部方法也明显压暗了两张使用中性参考的样片，课程版继续使用现有算法。 [本机人像成片对照](../../outputs/adaptive-reference-20261113/photo-room-match-baseline-20261207-a/portrait-comparison.png) · [映色课程成片与剪映预览](2026-12-07-current-course-vs-jianying.md)

## 比较方法

Photo Room 用亮度曲线、分通道颜色曲线、分色相饱和度和三段色轮做全局参考匹配。采用固定的 MIT 版本 `f78507c1011648337af6ec97c66e90bb4e9331f1`，原样运行 `matchlook.derive` 和 `matchlook.render`。三方沿用同一目标和参考。Photo Room 输出先生成满强度 sRGB PNG，再用映色已有的 RGB 强度合成，从 0% 到 100% 每 10% 取一档。表中强度是实验合成档。外部库在独立 Python 进程运行，规避它的 `colour.py` 和已有 `colour-science` 依赖重名。推理仅输入目标和参考，测区及作者成片仅用于事后测量。 [上游方法](https://github.com/Hiemenz/photo-room/blob/f78507c1011648337af6ec97c66e90bb4e9331f1/docs/PRESETS-AND-LUTS.md#match-reference-look) · [MIT 许可](https://github.com/Hiemenz/photo-room/blob/f78507c1011648337af6ec97c66e90bb4e9331f1/LICENSE) · [事前协议](../../experimental/adaptive-reference-20261113/photo-room-match-baseline-protocol.md)

| 样片与指标 | 映色研究 PNG | Photo Room | 剪映 |
| --- | ---: | ---: | ---: |
| 人像一，双颊冷向 | 35.37 | 14.83 | 13.40 |
| 人像一，双颊暖向 | 10.40 | 9.93 | 10.47 |
| 人像二，双颊冷向 | 18.06 | 17.35 | 9.02 |
| 人像二，双颊暖向 | 10.74 | 9.31 | 10.15 |
| 同画面色块，与参考的平均绝对差 | 1.62 | 4.18 | 10.53 |

单位为 RGB8。人像中先确认双颊传入的暖调相近，再量青光参考引起的双颊冷向，冷向越小代表此处受到的青光干扰越轻。人像一为 Photo Room 50% 和人像二为 40%，均由冻结的暖调差选出。人像采用已有 13 号 PNG 和剪映 11.9.3 原生预览。色块沿用映色和剪映 11.6 的实际 MP4 取帧，Photo Room 一列使用其满强度 PNG。两边浅背景的冷偏绝对值均有所改善，第一组从 10.21／5.54 降到 2.29／2.37，第二组从 3.81／3.17 降到 1.53／1.69。第一组 50%、60% 通过本轮联合测区门槛，第二组无档通过。在两组暖调都接近的 50% 档，第二组冷向升到 21.65。 [逐档测区和文件哈希](2026-12-07-photo-room-match-baseline-evidence.json)

## 反例与路线决策

- 两组 CAVE 中性参考在 80% 时都明显压暗成片。两张目标全图平均亮度约为 156／171，映色约为 112／112，Photo Room 约为 62／63。浅背景、两颊和全图均未过既有门槛。 [本机成片对照](../../outputs/adaptive-reference-20261113/photo-room-match-baseline-20261207-a/cave-author-comparison.png) · [受控输入说明](2026-12-07-cave-face-print-matched-light.md)
- 两组 REPID 作者对照在 80% 时，开关暖调参考所增加的脸部变化达到作者预期方向幅度的 107.1%／107.3%。实际脸部成片与作者预期仍差 13.54／11.69，原 13 号为 8.90／8.54，均未达到完整门槛。外部方法能传入暖调变化，初始颜色和亮度还有显著偏差。 [作者成片及评估方法](2026-12-03-repid-shared-temperature-replay.md) · [离线测量](2026-12-07-photo-room-match-baseline-evidence.json)
- 同图输入的三张满强度输出平均有 0.05、0.05 和 0.10 RGB8 变化。三张图均存在像素差异，同图保持要求为逐像素一致。现有课程版的同图旁路可保留原样。 [逐图读数](2026-12-07-photo-room-match-baseline-evidence.json)

保留外部方法作对照。证据支持进一步区分亮度分配、原色保持与有意暖调三个问题。任何后续候选还要在同一强度下通过人像、暗背景和同图控制。这轮素材都已用于开发。剪映人像记录是本机预览，结论覆盖两张静止人像的画面，正式自然度评价、运动视频、完整耗时和导出仍需独立验证。

## 复现

正反序各跑一遍，分别用时 16.84 秒和 16.95 秒。34 张 PNG 和数值回执逐字节一致。独立复算了 22 档的两颊、浅背景和新增端点，两张保存的人像在两种参考下的实际合成，三份色块误差，CAVE 全图亮度和 REPID 成片误差。上游五条 `test_matchlook.py` 检查也通过。已有环境缺少 `pytest`，测试进程仅以标准库的 `assertRaises`／`assertRaisesRegex` 承接上游的 `pytest.raises` 调用。上游源文件按 Git blob 和 SHA-256 核验，原样保留本机。

沿用[研究 Python 环境](2026-12-07-reference-toned-monochrome.md#复现)。本机上游目录保留 10 份固定源码、测试、许可文件及 `source.json`。文件列表和校验值在[数值回执](2026-12-07-photo-room-match-baseline-evidence.json)。准备既有的人像、CAVE、REPID 和色块实测输入后执行以下命令。脚本在读取已知评分信息前生成并保存外部调色。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$vendor = "$b/photo-room-match-source-20261207"
$py = '.tools/adaptive-env/Scripts/python.exe'
$env:PHOTO_ROOM_THREADS = '1'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& $py -X utf8 "$r/probe_photo_room_match_baseline.py" $b $vendor "$b/photo-room-match-baseline-$stamp-a"
& $py -X utf8 "$r/probe_photo_room_match_baseline.py" $b $vendor "$b/photo-room-match-baseline-$stamp-b" --reverse
~~~

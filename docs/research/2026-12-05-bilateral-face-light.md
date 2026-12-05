# 双颊侧光校正没有改善跨场景偏色

用自动面部关键点和皮肤概率定位左右脸颊，尝试去掉较亮一侧相对较暗一侧多出的颜色。Gros 和 Clemons 的 16 个实拍状态分别配未编辑及有意加暖的参考，共 32 张。所有参考均回到原 13 号，5 个按拍摄组合的联合开发检查均未通过。另有一个真实作者暖调版本触发，目标右颊的暖色变化从 4 降到 3 RGB8 码值，仍为同向。对当前彩色任务结束固定双颊校正。 [事前协议](../../experimental/adaptive-reference-20261113/bilateral-face-light-protocol.md) · [数值与文件身份](2026-12-05-bilateral-face-light-evidence.json)

## 暖色该保留多少，双颊差异不足以判断

旧方法直接取参考脸部颜色，或用眼周高亮估光。本轮选同一张参考图的两侧相应皮肤比较，利用空间均匀的通道增益在对数色比差中相消。暗侧近似环境光是工程假设，实际两侧皮肤、妆容、相机曲线、遮挡和裁切均可能破坏这个条件。只处理自动检测到的较亮半侧皮肤。普通调色仍走原工作台，从同样的 RGB8 目标与参考输入导出 PNG。目标测区和已知暖调仅在离线评分中使用。 [旧面部条件结果](2026-12-02-face-conditioned-chroma.md) · [旧眼周亮点结果](2026-11-21-gros-eye-light-anchor.md)

| 检查 | 读数 |
| --- | --- |
| Gros 与 Clemons 的 32 张受控参考 | 27 张低于亮度比或色差门槛，1 张双颊支持不足，3 号配的 Linus 目标未通过人脸准入，4 张参考回退。 |
| 具有足够皮肤支持的受控参考 | 两侧线性亮度比最高约 1.24，低于事前 1.25。几组虽有偏色，两颊没有足够明暗差触发这一侧光算法。 |
| Gros 2 实拍灯档 | 目标右颊色度变化仍为 12.29 RGB8，右白幕未编辑态最坏误差仍为 16.42 RGB8。 |
| Clemons 09 的五个实拍状态 | 目标右颊色度变化仍为 14.52 RGB8，右白幕未编辑态最坏误差仍为 7.06 RGB8。 |
| Mairi 真实作者暖调 | 编辑前后两颊亮度比分别 4.76 和 4.93，色比差范数约 0.044 和 0.086。只有编辑后触发。目标右颊红减蓝的中位响应由 4 降至 3，两处白幕仍为 2。 |
| 同图、无脸参考、无脸目标 | 3 个负例均与原 13 号逐像素一致。同图逐像素保持目标。 |

Gros、Clemons 的稳定 1.3、原 13 号、13 号减半及候选都未联合过线。Mairi 是两张作者成片的方向对照，没有目标作者成片，未计入联合分母。候选对其暖版参考改了 14,276 个像素，约占 2.98%。虽然参考图的脸外保持，这份改动经过 13 号的全图条件后，目标右脸颊平均只改变 0.20 RGB8，浅幕两处各约 0.07。结果说明当前触发方式在确需减轻偏色的样例上覆盖不足，在确有编辑的样例上也可能削弱风格。保留原 PNG 和正反例，不再改阈值尝试晋级。本轮未验证强侧光下的其他配准或暗部测量方式。 [既有的强侧光覆盖问题](2026-12-03-gros-opposite-side-light.md) · [本机作者对照](../../outputs/adaptive-reference-20261113/bilateral-face-light-20261205-b/mairi-author_choice-compare.png)

## 复现

本机增加一份 232,589 字节的 YuNet 2023mar ONNX，MIT 许可，SHA-256 为 `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4`。复用现有 OpenCV 4.11、MediaPipe 和 13 号环境。在 Windows 用模型字节创建检测器，避免 OpenCV 直接打开中文路径失败。人脸坐标和全部实图回执留本机。 [OpenCV Zoo 许可与模型说明](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) · [固定模型及哈希](https://huggingface.co/opencv/opencv_zoo/blob/d4938dfc9d4ec5d098bfa33e98b3f3345a236586/models/face_detection_yunet/face_detection_yunet_2023mar.onnx)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$m = "$b/yunet-cheek-landmarks-v1/face_detection_yunet_2023mar.onnx"
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:NO_PROXY = '127.0.0.1,localhost'
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_bilateral_face_light.py" $b $m "$b/bilateral-face-light-replay-a"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_bilateral_face_light.py" $b $m "$b/bilateral-face-light-replay-b" --reverse
~~~

反序完整运行约 164 秒。正序试跑已完成全部导出，评分阶段修正了图板接口后从原 PNG 重算。两遍 211 张 PNG 逐字节一致，三个 JSON 的主体读数逐项一致，导出回执的键序随运行方向变化。另核对 111 张正常入口导出的文件哈希、尺寸和解码状态。两版各 20 张 Clemons 原基线输出与归档逐字节一致。独立从作者成片重算四个测区的红减蓝变化。四项既有工作台评分测试通过。

后续彩色候选仍需在同光换内容、真实换灯和有意暖调上共同出片。有依据的新条件需要先证明能在实拍状态和作者编辑之间提供区分信息。单侧差异无法处理双侧一致的色变，继续扩大已失败的局部校正幅度没有这批证据支持。 [课程报告的固定开发对照](2026-12-05-original-plan-delivery-review.md)

# 两处实拍白墙的细节差在缩放和 8 位编码后低于门槛

用同一台相机的物理换灯 RAW 和平均颜色匹配的数字增益做配对，逐步测量两者的高频读数。复印室两处墙面在传感器采样阶段达到预定门槛，一处在缩小后掉线，另一处在 8 位量化后掉线，两处的 JPEG 都未通过。客厅两个墙面缺符合预定颜色变化条件的图块。本轮把天然线索的测量与成像信息损失分开，作为停止用此类高频读数识别普通参考 JPEG 的新增依据。 [事前协议](../../experimental/adaptive-reference-20261113/raw-detail-camera-stage-protocol.md) · [旧 JPEG 误判和目标成片](2026-12-04-reference-channel-noise.md)

## 怎样固定比较

沿用两间房各两个实际灯位的四份 RAW，来自同一 Sony ILCE-6500，均为 1/160 秒、f/5.6、ISO 200、24 mm。每个平坦图块使用固定相机白平衡，从 RGGB 采样取红、蓝和双绿均值。数字臂的三通道均值匹配实际换灯臂。两臂经过相同的 2×2 均值缩小、sRGB 传递函数和 JPEG85 编码步骤。这个 RGB 测量代理不涉及相机色彩矩阵、完整去马赛克或去噪。直接取自真实照片的两臂差异还可能含有材质细节、实际灯光不均和细微位移。 [原始拍摄身份和墙框](2026-12-03-mit-raw-crossed-opposed.md) · [RAW 泊松与高斯噪声模型](https://webpages.tuni.fi/foi/papers/Foi-PoissonianGaussianClippedRaw-2007-IEEE_TIP.pdf)

## 实测变化

| 复印室墙面 | 比较阶段 | 可测图块 | 符合理论方向 | 带符号中位数 | 两臂均色差 |
| --- | --- | ---: | ---: | ---: | ---: |
| 左墙 | 传感器采样 | 15 | 80.0% | 0.124 | 0.051 |
| 左墙 | 2×2 均值缩小 | 15 | 80.0% | 0.128 | 0.042 |
| 左墙 | 8 位编码 | 15 | 73.3% | 0.109 | 0.042 |
| 左墙 | JPEG85 解码 | 15 | 60.0% | 0.00036 | 0.280 |
| 右墙 | 传感器采样 | 28 | 75.0% | 0.153 | 0.020 |
| 右墙 | 2×2 均值缩小 | 28 | 53.6% | 0.044 | 0.020 |
| 右墙 | 8 位编码 | 28 | 60.7% | 0.113 | 0.020 |
| 右墙 | JPEG85 解码 | 0 | 缺测 | 缺测 | 0.169 |

符号中位数是红蓝高频读数的对数差，以预期方向为正。均色差先在每块内比较通道均值，以 RGB8 计。门槛为至少 8 块、至少 75% 同向、中位数不低于 0.10、均色差不超过 1。客厅左右墙分别有 15、12 个平坦块，但红蓝相对增益均达不到预定差值，仍列为缺测。复印室右墙 JPEG 的块均色仍接近，红蓝高频读数已无可测支持。 [逐块数值与身份](2026-12-05-raw-detail-camera-stage-evidence.json) · [本机左墙配对图](../../outputs/adaptive-reference-20261113/raw-detail-camera-stage-20261205-c/copyroom/wall_left/compare.png)

这批结果支持一项具体判断。即使两臂颜色已经配得很接近，一部分高频区别也只能在较早阶段观察到，不能把它当作普通 JPEG 的稳定依据。受控样本只有一台相机、两个可测墙框，且使用已知实拍配对。依据事前规则停止该线索的后续候选接入。跨场景仍需新的、能在普通参考成片里保留下来的编辑证据。

## 复验

复用本机 RawPy 0.28.0 与 LibRaw 0.22.2，读取四个固定原件，不改显影环境。正序 1.05 秒、逆序 1.08 秒，八张 PNG 与 JSON 逐字节一致。另从 JPEG 解码落盘图用独立卷积复算 43 个图块比较。模拟泊松对照 64 块全为预期方向，恒色对照缺测。既有工作台的四项测试通过。这是采样与编码诊断，图片候选、正式独立画质及视频流程尚待有合格方法后检验。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$src = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$src;$base/synclight-real-pixel-input/decoder"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$src/probe_raw_detail_camera_stage.py" $base "$base/raw-detail-camera-stage-replay-a"
& $py -X utf8 "$src/probe_raw_detail_camera_stage.py" $base "$base/raw-detail-camera-stage-replay-b" --reverse
~~~

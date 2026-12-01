# 从曝光预测扣除真实相机变档方向后，成片仍不稳定

保留普通两图的原冷暖预测，只从曝光系数中减去实拍变档的一个方向。原双轴候选、变档投影和统一缩减曝光系数三种路径，均为 0／5 个完整开发组合。新方法有两项旧通过失效，也未通过任何一折相机档案留出。停止在现有特征空间里使用这一条固定方向。 [事前协议](../../experimental/adaptive-reference-20261113/camera-exposure-direction-protocol.md) · [原曝光与暖色诊断](2026-12-02-paired-style-axis-control.md)

本轮沿用旧换灯研究的单方向投影和来源留出思路，改为约束当前双轴模型的曝光系数。新信息来自相机曝光档真实变化。旧研究在 13 号输出的线性 RGB 中减去实拍换灯方向，DAST 旧数据增强则没有单独修改当前曝光轴。本轮复算 455 张预览的原模型并核对历史预测，保留原限幅与 80% 强度。等量对照按系数范数缩减，匹配的是系数范数，具体图像的曝光幅度可能不同。 [旧换灯方向](2026-11-21-cross-source-capture-direction.md) · [旧 DAST 数据增强](2026-11-19-bg-real-exposure-training.md)

## 留出照相来源后的表现

每次只从另一档案估计一个方向。DAST 的五组来自三名参与者，曝光身份由公开采集表登记。手机的两组来自同一型号手机，快门有 EXIF 佐证，且当时启用自动白平衡。两套档案同一场景各自的曝光变化大小不同，数字亮／暗控制统一使用 ±0.14 自然对数增益。本轮用的是图像的全局统计特征，因此未做逐像素配准。 [DAST 样片](2026-11-19-dast-exposure-intake.md) · [手机同亮度对照](2026-12-02-phone-exposure-bracket-intake.md)

| 留出归档 | 预览编码 | 实拍两端的预测差中位数，原版 → 新方法 | 单组实拍预测差变小 | 两个有意编辑方向及幅度均保住 |
| --- | --- | ---: | ---: | ---: |
| DAST | 原样 | 0.182 → 0.248 | 3／5 | 2／5 |
| DAST | JPEG92 | 0.191 → 0.251 | 3／5 | 2／5 |
| 手机 | 原样 | 0.099 → 0.151 | 0／2 | 0／2 |
| 手机 | JPEG92 | 0.107 → 0.146 | 0／2 | 0／2 |

表中的预测差为两端曝光参数绝对差，单位是自然对数增益。各档案单独估计的首方向解释 81.1% 与 83.7% 的归一化实拍变化能量，两者夹角约 51.2°。共同投影在普通两图主臂只使曝光系数范数减少约 0.13%。留出结果说明，即使同档案内有明显主方向，也不能假定能转到另一档案。当前数据无法把差异归到快门、相机色彩处理、场景或采集幅度中的某个单一因素。

## 实际人像成片

- 四个 Clemons 人像组的所有 50 个轻暖响应分项保持通过。Clemons 10 的五张未编辑参考仍触发 +0.24 提亮上限。Clemons 09 到 Linus 的脸颊在参考实拍档之间的色度变化，从 2.80 升到 3.07 RGB8，越过 3 的旧门槛。
- 另一人像组最坏绝对 RGB 误差从 13.79 降到 13.12，幅度有限。Gros3 冷灯参考下，Linus 脸颊的有意暖色响应从 107% 降到 72%，低于 75%。因此即使模型的暖色系数相同，曝光轴改变也会影响实际暖调成片。该组的有意压暗仍为 0／12 个分项通过。
- 两对真实作者参考的脸颊暖调方向与压暗方向继续通过最低幅度检查。压暗方向合格的同时，三处脸颊的亮度改变量由约 −3.64、−4.35、−4.43，变为约 −2.28、−2.43、−3.00 RGB8。成片变暗方向有保留，参考作者并没有给出跨内容目标的预期幅度。 [本机四列成片](../../outputs/adaptive-reference-20261113/camera-exposure-direction-comparison.png) · [逐案数值和哈希](2026-12-02-camera-exposure-direction-evidence.json)

用已知曝光对分别刻画相机变化是一项可复用的反证。继续搜同一个方向的力度缺少收益依据。后续如果使用实拍曝光作迁移证据，需要两类幅度更接近的真实采集、可核验编辑，并在留出拍摄来源上同时检验方向与实际出片。当前阶段保留完整失败记录，普通两图彩色画质、独立例、人评及完整视频仍按原定标准推进。

## 复现

开跑前的第一次文件检查因逐轴回执哈希少录字符而退出。补正为既有哈希后，两遍正式 CPU 运行分别为 215.45、204.67 秒，67 个文件逐字节一致。独立核验约 93.22 秒，重抽相机特征、重算方向和门槛，并从磁盘核对 198 项原尺寸成片引用。旧训练源、手机和 DAST 档案在本机冻结，所有 PNG 出片后、评分前写入哈希回执。EGM 复核确定了旧限幅、留出计数规则和来源局限。媒体、完整回执和图板保留本机。

~~~powershell
$env:PYTHONPATH = 'experimental/adaptive-reference-20261113'
$env:OPENBLAS_NUM_THREADS = '2'
$base = 'outputs/adaptive-reference-20261113'
$a = "$base/camera-exposure-direction-replay-a"
$b = "$base/camera-exposure-direction-replay-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_camera_exposure_direction.py $base $a
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_camera_exposure_direction.py $base $b
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_camera_exposure_direction.py $base $a $b
~~~

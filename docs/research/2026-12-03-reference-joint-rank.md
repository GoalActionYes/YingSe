# 通道联合秩未能把真实换灯与有意暖调分开

用两档真实灯光和同一款暖调开关检验这条读数能否支持训练。计算同一像素在红、绿、蓝通道的并列中秩，形成三个 4×4 联合表。以另一拍摄来源的 PNG 为固定开关中心。真实留源结果为 **8／16**，与旧的绝对和去中心色比分位数相同。停止该读数的出片与训练。 [事前协议](../../experimental/adaptive-reference-20261113/reference-joint-rank-protocol.md) · [旧单图特征的实际成片](2026-12-03-centered-chroma-quantiles.md)

## 读数在什么情况下变化

在合成浮点图上，逐通道施加三条不同的严格增函数，联合表完全相同。让一个通道变为原先两个通道的线性组合后，描述距离为 0.19195。这里比较的是相同像素集合的通道内顺序。实际换灯、相机处理和 JPEG 编码都可能改变这种关系。

| 留出拍摄来源与编码 | 两档后期编辑的最小联合表距离 | 两状态间换灯的最大距离 | 开关判断 |
| --- | ---: | ---: | --- |
| MIT PNG | 0.01682 | 0.03914 | 四张均判未编辑 |
| MIT JPEG85 | 0.02920 | 0.03562 | 四张均判未编辑 |
| Gros PNG | 0.01874 | 0.30803 | 四张均判已编辑 |
| Gros JPEG85 | 0.09296 | 0.34269 | 四张均判已编辑 |

16 个输入中未编辑、已编辑各 8 张，分别只判断正确 4 张。合成单调不变的控制无法约束真实换灯只表现为简单通道变化。保留全部实际灯档、编辑开关和编码身份。 [共同配方与真实灯档](2026-11-30-shared-warm-look-shading-bend.md) · [逐张读数及出处](2026-12-03-reference-joint-rank-evidence.json)

四张 REPID 人像的正 25 都改变了联合表，但两个中心读出各有一个方向反转，发生在不同照片上，两者一致为正只有 2／4。该发布档位和固定暖调表不同，四组仅用于观察真实编辑的得分方向，未计入闭集通过。 [REPID 成片与来源](2026-12-03-repid-held-targets.md)

这套固定联合分布不能为普通单张参考提供足够的通用开关依据。本轮止于预检，保留所有反例。后续训练需要可复验的输入特征，在不同拍摄来源中更好地区分未编辑基准与指定编辑。真实换灯保护、有效风格、独立图片、人评和视频仍按完整验收。课程交付继续使用稳定版 1.3。

## 验证与复现

两遍运行分别 4.29 和 3.86 秒，两个 JSON 回执逐字节一致。另以整数累计频率从 24 张 PNG／JPEG 复算联合表，核对 16 个留源判断和四张真实编辑的分值差。结果 SHA-256 为 `83ff0d3201fe2b239d9919dace3dc3ee96ec665f05d6fb4080af617211b5b622`。图片、正式保留名单及完整回执留本机。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$script='experimental/adaptive-reference-20261113/probe_reference_joint_rank.py'
& ./.tools/adaptive-env/Scripts/python.exe $script $base "$base/reference-joint-rank-new-a"
& ./.tools/adaptive-env/Scripts/python.exe $script $base "$base/reference-joint-rank-new-b"
~~~

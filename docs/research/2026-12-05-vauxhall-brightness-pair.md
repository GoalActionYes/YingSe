# 提亮参考和白墙目标已完成技术预配

此前受限的 Vauxhall 通道两份 JPEG 已按原清单收到。两张均为 5712 × 4284，合计 9,503,622 字节，SHA-1 和公开版本记录一致。正反序核验覆盖本批六张原件，与 9,760 条已登记开发指纹和 65 条先前封存指纹比对，没有触发近重复预警。三组有作者记录的参考均已完成技术收件。 [文件历史与许可](https://commons.wikimedia.org/wiki/File:Vauxhall_tube_station_subway,_July_2024.jpg) · [原登记](2026-12-04-documented-reference-intake.md)

## 提亮的依据

两版统一按映色的图片解码处理，检验用 768 × 576 缩图中央区域。至少一个通道接近端点的像素不进入色彩读数，保留共同有效像素 321,968 个，占 89.82%。亮度差的中位数为 **+35.57 RGB8**，亮度梯度余弦为 0.963，二者达到事前资格线。中位色度分量变化为 0.00 和 −0.50 RGB8。这些是参考两版之间的读数，无法规定另一场景应当提亮多少。梯度数值也不足以作逐像素高精度几何配准。 [资格协议](../../experimental/adaptive-reference-20261113/vauxhall-brightness-pair-protocol.md) · [数值、原件身份与指纹](2026-12-05-vauxhall-brightness-pair-evidence.json)

## 固定目标和评估用途

目标沿用已封存的客厅白墙。根据既有测区资格，在两张无重叠预警、且署名不同的候选中，选择保留有效墙面像素更多的一张。客厅为 41,028 个，办公室为 792 个，后者作为备用。客厅和参考前后版本的最小指纹距离分别为 24、26，超过既有预警线 6。目标 JPEG 为 500 × 375，没有作者制作的对应成片。后续可以检验两次参考输入能否带来同向的亮度响应、有没有额外墙面偏色。两张参考来自同一照片，只计一组。 [白墙资格和测区](2026-11-20-white-wall-reserve.md) · [目标作者原页](https://www.flickr.com/photos/phil_g/2838213753/)

当前有三组技术预配。Dobson 用于看冷暖变化，Don Mills 用于看饱和度等综合色彩变化，Vauxhall 用于看提亮。仍需形成至少 30 组可追溯素材的开发与独立分组，覆盖人像、无人、明暗、饱和度、颜色关系和无需局部调整。正式独立评估已完成 0 组。当前还没有达到开发门槛的新候选，也没有新候选的真人自然评价或完整视频验收。预配样例保持封存，未展示或运行调色模型。 [冷暖预配](2026-12-04-documented-reference-resume.md) · [综合色彩预配](2026-12-04-documented-reference-don-mills.md) · [原完整验收要求](2026-11-13-adaptive-reference-start.md#验收与推进门槛)

## 本机复核

按[原收件协议](2026-12-04-documented-reference-intake.md#复现)在本机留下完整原件、冻结快照、收件回执及 `audit-a.json`、`audit-b.json`，两份收件校验逐字节相同。白墙预配也按正反序独立从原文件解码，两个报告逐字节相同。两份新 JPEG 的大小、SHA-1 和 SHA-256 用 PowerShell 另行核对一致。首次核验用基础环境缺少旧白墙脚本的依赖，另一次因手工抄写清单哈希过短在解码前中止。使用已有研究环境并只对两份已跟踪的清单统一 LF 计算指纹后，两遍复验均通过，与最初有效结果逐字节一致。完成后无需重新下载。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$pool = "$base/documented-reference-intake-20261205"
$walls = "$base/white-wall-reserve-input-v1"
$py = '.tools/vision-advisor-env/Scripts/python.exe'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '1'
$env:USE_TF = '0'
$env:HF_HUB_OFFLINE = '1'
& $py "$r/verify_vauxhall_brightness_pair.py" $pool $walls "$pool/brightness-pair-recheck-a.json"
& $py "$r/verify_vauxhall_brightness_pair.py" $pool $walls "$pool/brightness-pair-recheck-b.json" --reverse
~~~
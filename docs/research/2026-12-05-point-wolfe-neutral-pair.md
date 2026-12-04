# 冻结双方向参考与办公室白墙

Point Wolfe Bridge 两个版本已与封存的办公室白墙固定为一组技术预配。它能分别检查参考加暖及降饱和是否跟随版本改变，同时观察原本有轻暖光的白墙是否出现不合理的色偏。两版参考来自同一次拍摄，只计一个组。目标没有作者调色成片，参考方向可以定义检查，不能规定目标要变化多少。 [事前协议](../../experimental/adaptive-reference-20261113/point-wolfe-neutral-pair-protocol.md) · [文件、区域与版本记录](2026-12-05-point-wolfe-neutral-pair-evidence.json)

| 资料 | 本轮核验 |
| --- | --- |
| Point Wolfe Bridge | 沿用原定两版文件。暖色代理 +3、色度代理 −5，符合变暖并降低饱和度的说明。两版与办公室的近重复距离均为 24，报警线为 6。 [历史版本与许可](https://commons.wikimedia.org/wiki/File:Point_Wolfe_Bridge.jpg) |
| 办公室白墙 | 使用作者原页的 500 × 375 JPEG。固定墙面 792 个像素在有效范围，RGB 中位数为 152／155／142。此前客厅已作为 Vauxhall 提亮目标，两张墙的指纹距离为 26。 [目标作者页](https://www.flickr.com/photos/renaissancechambara/6141729818/) · [旧白墙测区](2026-11-20-white-wall-reserve.md) |
| Joergenkock3 | 原登记两版已收到，共 5,032,577 字节。共同有效像素约 66.08%，梯度相似度约 0.9946。色度中位数增加 14，亮度反差代理增加 19.04，另有暖色代理 +12，应作为综合色彩对照。较晚的旋转裁切版仍排除。保留为额外的封存参考，暂未指定目标。 [历史版本与许可](https://commons.wikimedia.org/wiki/File:Joergenkock3.jpg) |

四张原件与已登记的 9,760 条开发指纹、65 条封存指纹、前三组的六张参考原件，以及两个白墙目标复核，均未触发预警。也独立从原件复算了两版参考的 SHA-1、SHA-256 和办公室墙面有效像素。正反序的两份取件审核和两份配对回执各自逐字节一致。既有原件、缺件历史和封存分组保留。

技术预配现在共四组，分别用来核对冷暖、综合色彩、提亮和加暖伴随降饱和。另有一组增饱和并增反差的待配参考。正式独立画质验收仍为零组。候选须先过旧开发门槛，再对这些固定目标做同图、原样参考保色和参考版本变化检查，同时要继续补足原验收要求中的人像与无人负例。 [前次预配和完整要求](2026-12-05-vauxhall-brightness-pair.md)

## 复验

沿用[先前取件的 Python 环境与冻结快照](2026-12-05-documented-edit-axes.md#复现)。在新输出目录复制原快照及两个桥图原件。续取按同一版本清单进行，有取件回执后可离线核对。源照片、下载与完整回执留本机。

```powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$p = "$b/documented-edit-axes-retry-20261205"
$w = "$b/white-wall-reserve-input-v1"
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py "$r/verify_documented_edit_axes.py" verify $p --report "$p/evidence-forward.json"
& $py "$r/verify_documented_edit_axes.py" verify $p --report "$p/evidence-reverse.json" --reverse
& $py "$r/verify_point_wolfe_neutral_pair.py" $p $w "$p/pairing-a.json"
& $py "$r/verify_point_wolfe_neutral_pair.py" $p $w "$p/pairing-b.json" --reverse
```

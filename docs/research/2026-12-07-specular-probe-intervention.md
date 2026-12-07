# 小面积、未剪切的镜面反光没有解释跨场景人像偏色

在两间实际换灯的房间里，用独立发布的标注定位镜面球和漫反射灰球。只去掉镜面球的颜色、保留亮度后，映色 13 号输出在脸颊和浅背景上的最大换灯漂移，四组都改变不到 0.04 RGB8。原有漂移仍为 18–55 RGB8。对同样多的灰球像素做处理也没有取得可见收益。 [本机参考并排](../../outputs/adaptive-reference-20261113/specular-probe-intervention-20261207-a/references.png) · [本机两张人像成片](../../outputs/adaptive-reference-20261113/specular-probe-intervention-20261207-a/grades.png)

## 怎么区分镜面反光和普通实物颜色

固定 MIT 复印室和客厅的 14／24 灯位原片。Shedding Light 的标注分别记录漫反射灰球和镜面球。两间房每种材质分别保留 13,846 和 4,827 个两档都未剪切的内部像素，每种材质的修改量约占整幅参考的 0.92% 和 0.32%。对照把这部分像素改为同亮度灰色。选区外逐像素保持，取整引入的局部亮度差最多半码值。镜面区平均色度仍比灰球高约 1.8–2.5 倍，具备颜色干预条件。用原样参考和两种干预参考分别做普通双图推理。人工标注只用于离线制作对照。 [MIT 原片及授权](https://projects.csail.mit.edu/illumination/) · [Shedding Light 标注的固定发布](https://huggingface.co/datasets/JueGiroux/SheddingLightBenchmark/tree/f3c61c735473b90bf971aed3eb2168db682c4d5e/masks) · [事前协议](../../experimental/adaptive-reference-20261113/specular-probe-intervention-protocol.md)

| 目标与参考房间 | 原样参考的最坏换灯漂移 | 镜面去色 | 同量灰球去色 |
| --- | ---: | ---: | ---: |
| 人像一 · 复印室 | 26.35 | 26.32 | 26.31 |
| 人像一 · 客厅 | 55.38 | 55.39 | 55.40 |
| 人像二 · 复印室 | 18.27 | 18.24 | 18.25 |
| 人像二 · 客厅 | 43.01 | 43.02 | 43.02 |

表内单位为 RGB8。漂移先在同一目标上计算两档参考的输出差，再取两颊和两侧浅背景中较大者。原样、镜面与灰球三臂的有意暖调均没有联合通过。两处浅背景的暖调幅度约为预期的 31%–47%，远低于 75% 的下限。结果限定于这两间房的非剪切小面积反光。大面积彩色玻璃或墙面会占更多像素，本轮未测。停止按这类镜面反光做固定过滤，保留输入标注和成片。 [逐图数值和哈希](2026-12-07-specular-probe-intervention-evidence.json)

## 复验

只另取八份 MIT 许可标注，共 17,095 字节。核对固定发布的 LFS SHA-256、尺寸、二值编码及原片身份。正反序分别用时 20.89 秒和 20.50 秒，62 张 PNG 与数值回执逐字节一致。另核对干预选区外像素、亮度守恒、四个测区的换灯差和有意暖调误差。已用原片、标注、参考和实际成片均留本机。 [素材初次核对](2026-11-21-mid-room-light-intake.md) · [标注数据卡](https://huggingface.co/datasets/JueGiroux/SheddingLightBenchmark)

沿用[现有研究环境](2026-12-07-reference-toned-monochrome.md#复现)。从固定标注发布取得回执登记的八个文件，保留以场景命名的目录。使用此前已验证的 MIT 原片后，向新目录执行。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$m = "$b/shedding-light-mask-source-20261207"
$py = '.tools/adaptive-env/Scripts/python.exe'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& $py -X utf8 "$r/probe_specular_probe_intervention.py" $b $m "$b/specular-probe-intervention-$stamp-a"
& $py -X utf8 "$r/probe_specular_probe_intervention.py" $b $m "$b/specular-probe-intervention-$stamp-b" --reverse
~~~

# 实拍人像的瞳孔反光未保留足够的未剪白颜色

六张冷暖灯原片的 12 个眼球反光核心均未达到原生 RGB 取样线。核心共 178 像素，132 个至少有一个通道为 255，只有 25 个的三个通道都在 8–247。单个反光最多只有 5 个有效核心像素。维持关闭固定眼周取色和眼白扣色，也不把反光外围像素当作本组的光源颜色。 [事前协议](../../experimental/adaptive-reference-20261113/gros-corneal-core-preflight-protocol.md) · [原片和相机设置](2026-11-20-gros-portrait-light-intake.md) · [本机灰度中心位置简图](../../outputs/adaptive-reference-20261113/gros-sclera-annotation-board.png) · [逐像素局部图板](../../outputs/adaptive-reference-20261113/gros-corneal-core-20261206-a/compare.png)

## 为什么单独查反光

旧的眼周亮点可能混入眼白、眼睑及皮肤。旧眼白实验又表明真实换灯和有意后期都能改变同一类材质。本轮只判断可见点状反光的颜色是否可测。在原有灰度板上选出 12 个瞳孔或虹膜内的反光中心，从原始 JPEG 裁出 13 × 13 原生窗口，按固定灰度线确定核心。没有按颜色寻找更有利的边缘。两档光都使用相机自动白平衡，视图内的反光是否来自主要照脸光源也未单独校准。 [旧眼周亮点成片](2026-11-21-gros-eye-light-anchor.md) · [眼白成片与反例](2026-12-06-gros-sclera-cheek.md)

| 人物 | 核心像素 | 有效像素 | 至少一个通道为 255 | 四个核心均达标 |
| --- | ---: | ---: | ---: | --- |
| 01 | 65 | 10 | 46 | 否 |
| 02，同快门 | 50 | 2 | 43 | 否 |
| 03 | 63 | 13 | 43 | 否 |

共 5 个像素三个通道全为 255。每个核心之外另有 14–23 个灰度至少 100 且通道在有效范围的像素。窗口图板显示这些像素落在亮斑边缘及邻近虹膜，JPEG 也使用横向色度子采样。现有文件不能恢复被剪切的通道，也没有独立测量来保证边缘仍忠实反映灯光颜色。读取到的 255 是发布 JPEG 的值，无法定位饱和出现在传感器、相机显影还是压缩环节。 [完整读数、坐标和原片哈希](2026-12-06-gros-corneal-core-evidence.json)

今后遇到新实拍，仍以同一张图内的脸颊和浅色物为主。只有明确登记光源和相机设置、证实同灯复拍对齐，并在固定曝光的 RAW 或线性显影中保留足够反光通道余量，才值得把反光加入诊断。旧照片均为同一开发来源。本轮没有取得新的换灯素材、跨场景成片或实际画质升级。 [暖白试拍及复拍入口](2026-12-06-warm-capture-repeat.md) · [跨场景验收缺口](2026-12-06-adaptive-delivery-gap.md)

## 复现

两遍反向读取，14 个结果文件逐字节相同。另从原片按报告坐标独立裁切，逐像素核对落盘图片，并用 Pillow 灰度权重的整数公式重算 12 个核心的有效和剪白计数。素材与裁片留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$research = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$research;.tools/tf-convert-env/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$research/probe_gros_corneal_core.py" "$base/gros-corneal-core-repro-a"
& $py -X utf8 "$research/probe_gros_corneal_core.py" "$base/gros-corneal-core-repro-b" --reverse
~~~

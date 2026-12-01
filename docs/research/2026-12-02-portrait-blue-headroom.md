# 蓝通道平滑没有改善自动成片，旧高光误差主要在相框上

在 80% 强度和同一份目标原图上，把冷调的蓝通道硬裁切换为接近上限时平滑收敛。五组普通两图输入的新方案与旧方案逐像素一致，均为 0／5 完整通过。离线给正确曝光后，四组 Clemons 延续原有通过，Linus 采用 Gros 的两项整图暖调仍低于门槛。与等总改蓝量的统一减弱对照相比也未多通过。停止用末端平滑作为这组人像的修复。 [事前协议](../../experimental/adaptive-reference-20261113/portrait-blue-headroom-protocol.md) · [比较对象和原裁切诊断](2026-12-02-paired-style-axis-control.md)

## 实际成片

冻结历史冷暖和曝光预测，比较原硬裁切、蓝通道余量曲线、等总改蓝量的统一减弱。普通两图臂使用原预测的参数。已知曝光臂只用于定位渲染问题。先保存全部成片引用、修改产物及哈希，再按原协议评分。冷调为零、纯加暖和纯曝光保持原有计算。所有统一减弱状态均满足 0.05 RGB8 的平均改蓝量差容差。

| Linus 目标，离线给正确曝光 | 硬裁切整图暖调投影 | 平滑整图暖调投影 | 统一减弱整图暖调投影 |
| --- | ---: | ---: | ---: |
| Gros2 冷灯开关 | 0.60912 | 0.60908 | 0.60912 |
| Gros4 冷灯开关 | 0.63091 | 0.63089 | 0.63091 |

整图暖调投影的最低门槛为 0.75。平滑只改变这两个关态成片的 0.015% 和 0.004% 像素，最大差均为 1 RGB8。离线给正确曝光时，整个试验有七张图因平滑发生像素变化。两处失败仍在，旧通过项没有退化。图中使用已有原尺寸成片缩略预览。 [本机四列对照](../../outputs/adaptive-reference-20261113/portrait-blue-headroom-linus-board.png) · [逐组数值](2026-12-02-portrait-blue-headroom-evidence.json)

## 相框解释了整图分数的大部分缺口

出片后发现，目标 JPEG 解码后的四周本来带有一圈纯白相框。按从边缘连续的全白行列自动取矩形，内容坐标是 `(104, 104)–(1760, 2096)`，右、下边界不含端点。相框占 19.64% 像素，承担旧预期暖色响应平方和的 52.19%。两个失败项中，旧线性蓝通道超出上限的像素约 95.1% 位于相框，约 98.3% 在目标原图中蓝通道已是 255。照片内容范围内蓝通道为 255 的像素占 0.81%。

对同一批冻结结果只做诊断分解。排除相框后，原硬裁切的两项内容投影是 1.032 和 0.956，符合原响应幅度线。相框投影仅 0.222 和 0.333。旧受控答案把整个画幅都加暖，因此要求相框也改变。这里继续报告原整图失败。照片与相框的分解说明，这两项结果不适合用来判定照片内部的高光颜色恢复能力。普通两图臂仍有独立的曝光误估。

后续用新的固定协议明确发布图相框的预期行为。在裁切内容本身、带额外相框的同一内容及带真实白墙的画面中成对核对，分别检验图像内容是否保持一致、外加边框是否保留。沿用当前旧门槛报告全图，不用事后更换此次评分范围来取得通过。旧黑边试验观察的是参考端额外黑条，本次发现来自目标原来就有的白框。 [此前参考黑边试验](2026-11-24-reference-matte.md)

## 复现

两遍分别约 130.07 秒和 128.90 秒。读取冻结的逐轴参数及成片，重复的新结果按同一引用保留，未复制媒体。两遍 12 个文件逐字节一致。独立复算约 105.58 秒，共读取 348 次成片引用，校验历史参数和成片、蓝通道曲线、等改色量、区域门槛、整图判定及事后相框分解。由 EGM 复核后将全图裁切、旧超界范围、成片触顶和等量对照分别登记。输入照片和图板留本机。无需训练。

~~~powershell
$env:PYTHONPATH = 'experimental/adaptive-reference-20261113'
$env:OPENBLAS_NUM_THREADS = '2'
$base = 'outputs/adaptive-reference-20261113'
$a = "$base/portrait-blue-headroom-replay-a"
$b = "$base/portrait-blue-headroom-replay-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_portrait_blue_headroom.py $base $a
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_portrait_blue_headroom.py $base $b
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_portrait_blue_headroom.py $base $a $b
~~~

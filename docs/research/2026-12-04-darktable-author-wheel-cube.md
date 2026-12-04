# 已知作者色轮的 sRGB CUBE 与表达边界

两份从作者参考记录提取的无蒙版色轮已生成普通 64³ CUBE。用 OpenColorIO 读入实际文件，在室内人像、山坡人像和逆光婚礼上重放，三组都达到事前门槛。色表内置既定 80% 线性混合，适用于普通 sRGB 图像。完整色表留本机课程研究，参数来源是公开作者设置，未打包到映色。 [本机对照图](../../outputs/adaptive-reference-20261113/darktable-author-wheel-cube-20261204-e/compare.png) · [冻结协议](../../experimental/adaptive-reference-20261113/darktable-author-wheel-cube-protocol.md) · [前序色轮验证](2026-12-04-darktable-author-wheel-portability.md)

本机文件可分别查看。 [首版色轮 CUBE](../../outputs/adaptive-reference-20261113/darktable-author-wheel-cube-20261204-e/Tim-complex-sRGB-80.cube) · [简化版色轮 CUBE](../../outputs/adaptive-reference-20261113/darktable-author-wheel-cube-20261204-e/Tim-simple-sRGB-80.cube)

| 目标 | 相对直接显影的最高区域误差 | 区域中最高的第 99 百分位误差 | 两版差分幅度 |
| --- | ---: | ---: | ---: |
| 室内人像 | 0.373 | 1 | 102.7% |
| 山坡人像 | 0.355 | 1 | 101.8% |
| 逆光婚礼 | 0.565 | 1 | 101.5% |

前两项误差单位为 RGB8，第一项为区域平均绝对差，第二项为测区内逐通道绝对误差的第 99 百分位。单通道最大误差分别为 2、2 和 3。映色 CPU 查表与 OpenColorIO 的读回结果按相同线性插值交叉验证。差分幅度为相对直接执行两份作者色轮之间变化的整图投影。 [全部测区、读回误差和文件哈希](2026-12-04-darktable-author-wheel-cube-evidence.json)

引导滤波暗部／高光的反例里，婚礼有 39,518 种完全相同的输入 RGB 需要输出不同 RGB，山坡人像有 65,780 种。给每种输入 RGB 分配一个最优固定输出，整图平均绝对误差仍至少为 0.655 和 0.479 RGB8。这是该空间效果无法逐像素由普通 CUBE 准确表达的实图证据。 [已冻结的空间成片](2026-12-04-playraw-shadows-resized-input.md)

## 复核与复现

首轮未附 sRGB 配置文件的 RGB16 色卡被当作线性数据，关闭态最大差 73。附上已验证的 sRGB ICC 后最大差为 1。最初把映色写表的 80% 档位当成线性混合，写进了满幅效果。用直接显影核实后，改为在写表前将调色结果与原节点按既定比例合成，再用映色既有的 CUBE 格式写出。接受门槛维持原协议。 [PNG 的 ICC 块格式](https://www.w3.org/TR/png-3/#11iCCP)

正反序的 CUBE、数值报告和评分图逐文件一致。复核实际 CUBE 节点、落盘成片及固定区域的误差和幅度。使用 [5.6.2 和研究依赖](2026-12-04-darktable-author-version-replay.md#复现与复核)，并沿用本机 OpenColorIO 每遍写入独立目录。普通双图的自动判断与实际视频处理仍待验证。

```powershell
$base='W:/outputs/adaptive-reference-20261113'
$driver='W:/experimental/adaptive-reference-20261113/probe_darktable_author_wheel_cube.py'
$cli="$base/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
& W:/.tools/adaptive-env/Scripts/python.exe $driver $base $cli "$base/darktable-author-wheel-cube-repro" --reverse
```

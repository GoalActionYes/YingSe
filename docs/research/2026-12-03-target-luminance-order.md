# 恢复目标的亮度顺序未通过人像开发对照

让研究版 13 号的亮度按目标原图从暗到亮重新分配，白幕仍明显偏暗，两张原本正确的局部提亮成片都丢掉约九成脸颊提亮。三个已用拍摄来源和三种显影开关共九组，新增完整通过为 0。结束全图亮度排序回配。稳定版 1.3 和研究版 13 号继续使用原有路径。[事前协议](../../experimental/adaptive-reference-20261113/target-luminance-order-protocol.md)

## 白幕、肤色和明暗的实际变化

Mairi 的两张参考分别使用同一张照片的窗框和灰墙设置。目标和 13 号原尺寸 80% 导出固定，候选重新分配亮度，输入色度在色域压缩和量化前保持原成片值。该作者没有为目标照片提供理想明暗设定，下表用于观察变化，单位为 BT.709 编码亮度相对目标原图的中位差，RGB8 码值。

| 目标区域 | 13 号 | 排序回配 |
| --- | ---: | ---: |
| Gros 右白幕 | −73.07 | −69.78 |
| Gros 左脸颊 | −26.06 | −32.71 |
| Gros 右脸颊 | −30.20 | −38.99 |
| Linus 脸颊 | −23.51 | −34.87 |

Gros 右白幕改善 3.28 码值，未达到事前要求的 5。两张参考之间的暖色响应在三处脸颊仍同向（红减蓝中位变化为 +3、+4、+4 码值），但三处脸颊更暗。Linus 两张出片的亮度分布未通过保真门槛。九组受控开发对照中，Gros 暖调右脸颊的开关响应 RGB8 平均绝对误差从 3.28 降至 2.93，低于 3 的门槛。响应幅度仍未达 75% 下限，开启态对离线编辑答案的误差由 2.49 升至 3.63。折半版是目标原图和 13 号 80% 成片的等权混合。折半版和原 13 号也没有完整通过这九组。[两张目标的本机对照](../../outputs/adaptive-reference-20261113/target-luminance-order-20261203-a/author/gros/compare.png) · [Linus 本机对照](../../outputs/adaptive-reference-20261113/target-luminance-order-20261203-a/author/linus/compare.png)

对两张已知正确的局部提亮成片应用同一排序方法，候选的逐像素脸颊亮度变化在期望提亮方向上的投影比例为 8.1% 和 11.1%，低于 75% 下限。期望变化由编辑器开启、关闭的成片按 80% 强度计算。两张输出的整图亮度分布差均小于 0.011 码值。两侧白幕均未增加额外亮度误差。已知局部成片用于检验该方法会不会抹掉真实编辑。[局部提亮反例一](../../outputs/adaptive-reference-20261113/target-luminance-order-20261203-a/local/2/compare.png) · [局部提亮反例二](../../outputs/adaptive-reference-20261113/target-luminance-order-20261203-a/local/4/compare.png)

## 保留整图亮度分布的限制

同亮像素被赋予相同亮度，避免沿像素坐标任意拆分。重新量化前的平均亮度保持，但 Linus 的两个出片发生同亮像素分组引起的亮度区间合并。落盘成片的排序亮度差达到 3.55 和 3.51 码值，超过 0.55 门槛。其余 31 张最大值为 0.0772。无从把最差两张的变化完全归因于空间分配。均匀压暗的灰阶对照和三张同图成片逐像素保持。

结果确认固定按目标原亮度排序会抹去有效局部明暗变化。跨场景人像彩色候选仍需同时保住风格、肤色、浅色环境和明暗。后续优先使用有明确编辑意图、原尺寸目标成片的对照来判断应保留哪些变化。该结果不进入最终独立评价，也未验证视频。

## 复现与复核

两遍运行耗时 49.16 和 46.53 秒，48 份文件字节一致。复核脚本逐图校验哈希，从落盘像素独立复算 33 张亮度分布和分配误差、作者区域亮度与红减蓝中位数，以及局部提亮投影比例。其余评分由出片脚本计算。原始照片、输出图和完整回执保留本机。[数值摘要](2026-12-03-target-luminance-order-evidence.json)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$python='./.tools/adaptive-env/Scripts/python.exe'
$research='experimental/adaptive-reference-20261113'
& $python "$research/probe_target_luminance_order.py" $base "$base/openstill-look-intake-source" "$base/target-luminance-order-new-a"
& $python "$research/probe_target_luminance_order.py" $base "$base/openstill-look-intake-source" "$base/target-luminance-order-new-b"
& $python "$research/verify_target_luminance_order.py" $base "$base/target-luminance-order-new-a" "$base/target-luminance-order-new-b" "$base/target-luminance-order-new-verified.json"
~~~

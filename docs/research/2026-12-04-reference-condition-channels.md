# 参考亮度统计可让肤色反向，冻结亮度仍不足以恢复风格

用 13 号的同一套权重和原尺寸渲染，把参考编辑前后对应的 Y′、Cb、Cr 统计逐项或组合换入。两端完整统计逐像素复现原工作台导出，混合统计用于定位现有模型的输入响应。覆盖 Fuji 作者调色、华盛顿大学屏幕补光、MIT 房间和 Pixel Cube 出版图四类已用开发来源。两个实拍人像来源复用同一张目标，结论只针对这些照片。 [事前协议](../../experimental/adaptive-reference-20261113/reference-condition-channel-protocol.md) · [数据及哈希](2026-12-04-reference-condition-channels-evidence.json)

## 反向从哪里传过来

| 有意调色和测区 | 13 号完整换入 | 只换 Y′ | 只换 Cb／Cr |
| --- | ---: | ---: | ---: |
| Pixel Cube 偏青参考加暖，目标左脸颊 | −15.5% | −36.3% | 21.2% |
| Pixel Cube 平光参考加暖，目标左脸颊 | 40.6% | −20.0% | 61.6% |
| Fuji 樱花切换 Classic Chrome，目标面部皮肤 | 33.1% | 16.0% | 13.7% |
| UW 第 2 段基础实拍加暖，目标右白幕 | 24.4% | −7.4% | 35.1% |

表中为实际成片开关差在预期 RGB 变化方向上的投影比例，75%–125% 为既有幅度范围。Pixel Cube 偏青一例中，只换 Y′ 让目标左脸颊的中位编码亮度下降 4.56 码值，响应误差由完整换入的 7.43 升到 7.86 RGB8。保留旧亮度统计、只换两项色度时，变化方向转正，误差为 4.47 RGB8，仍超过 3 的门槛。基准成片已有的偏青仍可在对照图里看到。 [偏青参考的本机成片](../../outputs/adaptive-reference-20261113/reference-condition-channels-a/pixel-f12-2-base-edit.png) · [Fuji 本机成片](../../outputs/adaptive-reference-20261113/reference-condition-channels-a/fuji-portrait-edit.png)

Fuji 的真实作者编辑需要保留亮度贡献，冻结 Y′ 后反而从 33.1% 降至 13.7%。MIT 房间的参考实拍换灯也没有因冻结 Y′ 而稳定，目标右墙漂移由完整换入的 4.20 增至 4.70 RGB8。在 Pixel Cube 偏青案例中，三项单独变化相加与三项同时换入的成片还有 1.02 RGB8 的肤色差距。各通道影响受组合条件影响。

**七个有意编辑方向中，没有一个能靠任一固定通道组合使全部登记区同时达标。** 本轮停止固定冻结或只换一部分统计的做法。可保留的结论是，参考亮度在某些输入里会压过预期的色彩变化。下一版候选需要从普通输入估计有意改变的亮度和色度，并单独检查参考灯光的影响。没有启动训练，也没有进入独立画质、人评或视频验收。

## 复现

继续使用已登记的四类参考、目标、区域与已有环境。两次各 80 张实际渲染和 10 张对照板逐文件同哈希，每次 20 次端点比较均逐像素等于历史导出。另从 Pixel Cube 两档的落盘成片复算 32 项投影与绝对误差。原始素材、会话、图板和权重留本机。 [运行环境](2026-12-04-real-reference-regression.md#怎么复现)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$py='.tools/adaptive-env/Scripts/python.exe'
$script='experimental/adaptive-reference-20261113/probe_reference_condition_channels.py'
& $py $script $base "$base/reference-condition-channels-check-a"
& $py $script $base "$base/reference-condition-channels-check-b" --reverse
~~~

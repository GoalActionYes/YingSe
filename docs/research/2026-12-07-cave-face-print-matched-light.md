# 同画面真人和纸质肖像的暖光对照

哥伦比亚大学 CAVE 的反射率场景同时包含真人、同一人的纸质肖像和灰阶卡。在真人脸上匹配数字暖调与重建暖光后，双颊平均颜色误差最大为 0.102 RGB8，灰卡白格仍差 3.471 RGB8，取得了一个新的强暖光开发对照。暖光降到四分之一时，灰卡白格只剩 0.665 RGB8，缺少预定的区分幅度。两张异景人像在最新版正常出片中均未通过旧标准。 [发布者的采集说明](https://cave.cs.columbia.edu/old/publications/pdfs/Yasuma_TR08.pdf#page=27) · [本机完整暖光成片](../../outputs/adaptive-reference-20261113/cave-face-print-matched-light-20261207-a/comparison.png) · [本机较弱暖光成片](../../outputs/adaptive-reference-20261113/cave-face-print-quarter-light-20261207-a/comparison.png)

## 素材与比较方式

项目只从 Columbia CAVE 的公开下载链接取得一个 ZIP 和官方预览，分别为 11,896,304 和 277,644 字节。核对发布长度、ETag、ZIP 内置校验和及 31 个波段身份。对测得反射率用 D65 白光和标准 A 暖光积分，在统一曝光下输出 sRGB。数字臂在白光成片上用全局线性通道增益，使真人两颊的合并均值与重建暖光相同。低幅度对照按归一后的 D65 75%、A 25% 混合光谱，使用同一预设和测区。物体反射率来自实体测量，改变的光源与数字暖调均为计算形成的受控条件。本轮没有新增真实换灯录像或作者编辑前后记录。官方场景页未列再分发许可，发布原件和生成成片保留本机。 [CAVE 下载页](https://cave.cs.columbia.edu/repository/Multispectral/RealandFake) · [完整暖光事前协议](../../experimental/adaptive-reference-20261113/cave-face-print-matched-light-protocol.md) · [低幅度事前协议](../../experimental/adaptive-reference-20261113/cave-face-print-quarter-light-protocol.md)

| 源参考里的比较区域 | 标准 A 暖光 | 四分之一暖光 |
| --- | ---: | ---: |
| 真人双颊中的最大值 | 0.102 | 0.019 |
| 纸质肖像双颊中的最大值 | 1.848 | 0.344 |
| 灰卡白格 | 3.471 | 0.665 |
| 整幅参考逐像素差 | 0.955 | 0.222 |

表内单位为 RGB8。前三行是重建暖光和相应数字参考之间的区域均值颜色差。标准 A 暖光是限制更强的压力样例。较弱的情况更接近日常调色，现有几个物理测区的差距全部低于 3 RGB8。这个结果仅说明这组可观察线索随暖光幅度降低而变弱。 [逐区数值与原件身份](2026-12-07-cave-face-print-matched-light-evidence.json)

## 普通两图出片

两张目标分别与白光参考、重建暖光参考和数字暖调参考配对。用冻结权重、80% 强度和默认手调出 13 号 PNG。重建照明的预期保留目标色。数字臂以相同配方应用到目标得到离线期望，不另做曝光调整。

完整暖光时，两张目标各自的重建暖光和有意暖调成片整图只相差 0.59、0.85 RGB8。四分之一暖光时缩小为 0.14、0.17。低幅度组的四个脸颊只传入期望暖调的 40.3%–54.4%，两张目标均低于 75% 门槛。白光参考本身已明显压暗画面，不能把较小的开关变化当作自然度提升。这个新素材可以用来检查「不该借的灯色」和「需要保留的数字暖调」是否被同一个全局估计混在一起。 [既有肤色与背景的主对照](2026-12-07-current-course-vs-jianying.md)

## 复验与范围

完整暖光和四分之一暖光的两个执行次序分别得到一致的 14 张 PNG 和回执。独立从保存图重算六个参考区域、两张目标的误差和响应。用 16 号视频颜色一致试用版 b3c93d1 的正常上传、分析和导出验证，两档共 12 张普通 PNG 与研究输出逐像素相同，两个同图控制也逐像素保留原色。这次入口验证共 21.45 秒，包含去掉源光谱已知最左四列后的额外出片。去掉四列后，成片与对应旧出片的最大整图平均差为 0.426 RGB8。首次调用曾因复用带 PDF 依赖的驱动中止，随后换为既有 PNG 驱动完成。 [CAVE 四列说明](https://www5.informatik.uni-erlangen.de/indexb1c1.html?L=&id=1876&type=98) · [本机正常出片回执](../../outputs/adaptive-reference-20261113/cave-face-print-course-replay-20261207/replay.json)

现有证据新增同框真人与浅色物的开发压力样例，尚缺常规画面的真实双档换灯与编辑记录。素材已用于开发，正式独立库保持封存。课程版代码未改。

复用[研究环境](2026-12-07-reference-toned-monochrome.md#复现)，只从官方来源把以下两个同名文件放入本机目录。 [光谱 ZIP](https://cave.cs.columbia.edu/old/databases/multispectral/zip/photo_and_face_ms.zip) · [原作者预览](https://cave.cs.columbia.edu/old/databases/multispectral/images/photo_and_face.png)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$source = "$b/cave-face-and-print-public-intake-20261207"
$py = '.tools/adaptive-env/Scripts/python.exe'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& $py -X utf8 "$r/probe_cave_face_print_matched_light.py" $b $source "$b/cave-full-$stamp"
& $py -X utf8 "$r/probe_cave_face_print_matched_light.py" $b $source "$b/cave-quarter-$stamp" --quarter-warm-light --reverse
~~~

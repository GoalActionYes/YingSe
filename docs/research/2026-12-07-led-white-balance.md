# 灰卡一致后，映色的跨灯人像差异仍超线

相机使用 18% 灰卡校白后，四张参考图的灰块和双颊颜色彼此更接近。映色实际成片中，最差的一对脸颊误差却从 3.99 升至 6.95 RGB8。对同一张原 JPEG 用同框灰块校正能减少部分成片差异，最差关键区仍有 4.59 RGB8。给参考加上有意暖调后，其浅背景响应最高只达到已知目标的 26.1%。本配置未同时通过跨灯差与风格保留门槛。 [事前协议](../../experimental/adaptive-reference-20261113/led-white-balance-protocol.md) · [本机实际对照](../../outputs/adaptive-reference-20261113/led-white-balance-20261207-c/comparison.png)

## 参考校白与成片变化

| 四组源灯具的六对比较 | 5600 K 预设白平衡 | 作者的相机校白 | 同框灰卡校正 |
| --- | ---: | ---: | ---: |
| 参考灰块色度平均差 | 4.67 | 0.75 | 0.00 |
| 参考左颊色度平均差 | 6.33 | 2.33 | 2.67 |
| 参考右颊色度平均差 | 5.58 | 2.96 | 2.25 |
| 成片关键区超过 3 RGB8 | 15／24 | 14／24 | 7／24 |
| 成片最差关键区差值 | 3.99 | 6.95 | 4.59 |

源图色度取同材质区域的红减绿和蓝减绿，按六个灯具配对求平均。成片在同一目标上按六对四区计算 RGB8 平均绝对误差。相机校白列的最差值来自 Lupo Soft 与 Luxli 的右颊，按编码亮度计平均绝对差为 6.90。它的通道差大体同向。相机原始照片是另一拍，光束、照度、姿态与显影可能影响这些读数，无法只归因于白平衡。

同框校正只读同一张旧成片的灰块，线性 RGB 增益保留该块亮度。校正后 Lupo 与 Lupo Soft 的参考灰块均为 123 RGB8，整张参考的编码亮度中位数仍分别为 53.49 和 69.92。相应成片左颊三通道差分的中位数为 [5，5，4]。这组的剩余差异主要沿明暗方向，不能以灰块中性作为肤色和明暗匹配的充分条件。

## 有意调色的保留程度

四张预设参考分别应用原有 OpenStill golden-hour-skin 调色表，同时对各自开关两份图做灰卡校正。已知的目标同款暖调仅用于计分。校正后两个浅背景的响应为目标编辑方向的 6.3%–26.1%，左右脸颊为 17.8%–87.7%。16 项中，仅 Lupo Soft 的双颊达到响应幅度和开关误差门槛，没有一个灯具同时满足双颊和浅背景。原预设白平衡路径通过 0／16。即使局部开关响应合格，校正后的绝对脸颊成片对已知成片误差仍为 14.78–19.67 RGB8，原色偏离仍待处理。 [配方来源](2026-11-30-openstill-look-supervision-intake.md) · [逐对及逐区数据](2026-12-07-led-white-balance-evidence.json)

结束「先把参考统一校到中性，再用现有映色直接迁移」的配置。该组的输入统计支持分别核对参考亮度、同材质的色度和实际编辑响应，三项仍需在受控同灯复拍中交叉判断。两次相机拍摄的源图及灯具条件归入开发数据。正式独立画质、真实人评和视频仍沿用完整要求。 [采集与预检入口](2026-12-06-screen-light-capture.md)

## 复验

在已核验的课程候选 fc8e9a1 上按原方式上传、分析并导出 20 张调色 PNG，固定强度 80% 和默认微调。四份原预设白平衡输出均与上一轮成片哈希相同，同图旁路逐像素保持。前两遍生成的所有成片和数值一致，图板因为按任务执行顺序显示而不同。固定五列顺序后完整重跑，两遍共核对每份运行的 43 张 PNG 和结构化回执。另从实际 PNG 复算 72 项成片距离和 32 个区域的风格指标。首次准备中的通用 sRGB 函数带入了不相关的研究模块，改用项目内同公式的独立函数后再出片。完整照片和成片留本机。

复用[上一轮灯具照片和本机运行环境](2026-12-07-published-led-capture.md#复验)。把四张相机校白原图按以下链接名保存到本机研究输出根下的 newsshooter-native-wb-20261207。共 165,146 字节，身份在程序中固定。上一轮研究的 openstill-look-intake-source 和 published-led-capture-20261207-b 目录随本机项目保留。 [摄影师的同灯样片说明](https://www.newsshooter.com/2020/06/30/lupo-superpanel-full-color-30-review-2/#Skin_Tones)

- [lupo.jpg](https://media.newsshooter.com/wp-content/uploads/2020/05/DSC_7699_01-740x493.jpg)
- [lupo-soft.jpg](https://media.newsshooter.com/wp-content/uploads/2020/05/DSC_7693_01-740x493.jpg)
- [luxli.jpg](https://media.newsshooter.com/wp-content/uploads/2020/05/DSC_7690_01-1-740x493.jpg)
- [gemini.jpg](https://media.newsshooter.com/wp-content/uploads/2020/05/DSC_7706_01-740x493.jpg)

~~~powershell
& $py -X utf8 "$r/probe_led_white_balance.py" $b $course "$b/led-white-balance-repro-a"
& $py -X utf8 "$r/probe_led_white_balance.py" $b $course "$b/led-white-balance-repro-b" --reverse
~~~

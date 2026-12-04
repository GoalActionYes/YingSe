# 用对数坐标拟合调色，局部有改善，六方向仍未通过

在六个有真实作者前后图的开发方向上，比较线性 RGB 仿射拟合与对数 RGB 仿射拟合。两臂都从同一参考前后样本学十二个参数，最小化相同的显示 RGB 残差，使用原尺寸并按 80% 合成。对数坐标用于检验相对颜色变化能否从一个亮度范围迁移到另一个亮度范围。两臂各 **0／6** 完整通过。既有配对三次拟合仍有 4／6 过线。 [事前协议](../../experimental/adaptive-reference-20261113/log-affine-colour-replay-protocol.md) · [本机前后图](../../outputs/adaptive-reference-20261113/log-affine-colour-replay-20261205-a/compare.png)

| 目标及分区 | 线性仿射 | 对数仿射 | 既有配对三次拟合 |
| --- | ---: | ---: | ---: |
| REPID 0804 脸部 | 3.62 | 2.46 | 0.66 |
| REPID 1831 浅色区 | 6.36 | 2.67 | 0.41 |
| Gold 200 室内右脸颊 | 5.32 | 9.73 | 1.50 |
| 暗场人像脸颊 | 8.95 | 11.12 | 10.10 |
| 白砖墙人像脸颊 | 27.85 | 35.39 | 26.18 |
| 白砖墙墙面 | 47.46 | 28.60 | 20.59 |

单位为 RGB8 MAE，整图及各重点区域上限为 3，预期风格幅度须在 75%–125%。REPID 1831 的浅色区幅度从 138.6% 收至 115.7%，误差也进入门槛，但整图仍为 3.011、人物外区域为 3.171。白砖墙成片在对数拟合后有所接近，脸部误差变大，墙面依然过量。暗场浅衣袖只传出约 13.4% 的风格。保留这两个实际方向不同的反例。 [逐区域评分和回执](2026-12-05-log-affine-colour-replay-evidence.json)

两臂全部完成参数求解，但六组参考的留出精度和跨场景颜色都没有同时达标。对数臂在两个 REPID 参考的留出都过线，跨场景仍有明显差距。已有匹配前后图的三次拟合仍可在四组人像用作渲染正对照。停止通过替换简单对数常数改进这两组仿射路径。最终产品仍要从单张普通参考和目标图获得有效颜色变化。本轮使用的 log1p 坐标建立在解码 sRGB 上。真实的场景对数编码另有明确的传递函数和记录域。 [ARRI 对场景对数编码的说明](https://www.arri.com/en/learn/camera-systems/image-science/log-c)

## 复现与复核

正反序出片约 11 秒和 11 秒，12 张成片、一张图板及两组 JSON 逐字节一致。256 项恒等色码与解析导数核查通过，独立复算 12 个参考留出误差和 52 项落盘区域评分。已有工作台四项测试通过。既有产品或封存输入未参与改版。照片和完整成片留本机。

使用[此前人像对照的研究环境](2026-12-04-canon-authored-cross-scene.md#复现)与[已归档的共用 Filmic 显影](2026-12-05-leniwiec-common-filmic.md)。

```powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py "$r/probe_log_affine_colour_replay.py" $b "$b/log-affine-colour-replay-repro-a"
& $py "$r/probe_log_affine_colour_replay.py" $b "$b/log-affine-colour-replay-repro-b" --reverse
& $py -m unittest -q test_warmth_development_workbench
```

# 去掉叠加的明暗曲线后，跨场景偏色仍存在

此前把公开的 Film Stock 样式追加到 darktable 5.6.2 默认显影后，日志记录了 Sigmoid 和 Filmic 两个明暗映射。按 darktable 手册常用的单映射方式，这轮在样式开态的私有数据库中只关闭默认的 Sigmoid。两张未调底图保持逐像素一致，样式里的 Filmic 及另外七个模块实例均保留。其余处理模块的调用次数与旧开态相同。原生开态与关态配准保持，继续使用同一脸颊和浅色材质测区。 [darktable 明暗映射说明](https://darktable-org.github.io/dtdocs/en/overview/workflow/tone-mapping/) · [事前协议](../../experimental/adaptive-reference-20261113/leniwiec-single-mapper-protocol.md)

## 颜色偏差和样式幅度

两套标准成片分别是双明暗映射及单明暗映射的原生输出。下表读数为同一 13 号普通双图流程与各自标准成片的误差，以及换参考前后沿预期样式方向的变化幅度。13 号算法、权重及 80% 强度均固定。

| 目标测区 | 关态误差 | 开态误差，双 → 单映射 | 风格幅度，双 → 单映射 |
| --- | ---: | ---: | ---: |
| 暗场，整图 | 17.40 | 18.93 → 16.08 | 36.5% → 36.6% |
| 暗场，脸颊 | 21.45 | 24.31 → 15.43 | 35.1% → 34.1% |
| 暗场，浅衣袖 | 29.71 | 32.43 → 29.06 | 17.7% → 21.4% |
| 白砖墙，整图 | 42.00 | 49.69 → 47.78 | 54.5% → 91.3% |
| 白砖墙，脸颊 | 40.65 | 60.35 → 56.36 | −3.8% → 3.8% |
| 白砖墙，墙面 | 49.23 | 64.58 → 58.75 | 75.0% → 106.1% |

误差单位为 RGB8 MAE，门槛为 3，幅度范围为 75% 至 125%。使用单明暗映射后，墙面和整图的风格幅度都进入范围，白砖墙人像的脸颊基本没有收到预期变化。用未编辑参考时，白墙压暗和目标脸颊偏色继续与上一轮逐像素一致。两方向完整通过数仍为 0。 [本机图板](../../outputs/adaptive-reference-20261113/leniwiec-single-mapper-20261205-a/compare.png) · [数值与文件身份](2026-12-05-leniwiec-single-mapper-evidence.json)

离线给出参考前后图后，白砖墙方向的参考留出误差由 3.35 降至 1.25，达到本轮参考侧门槛。目标墙面误差仍有 14.77 RGB8，风格幅度由 86.5% 升至 166.4%。另一个方向参考侧误差 1.57，暗场浅衣袖只传出约 15.0% 的预期变化。两个开态仍未完整通过。结果支持保留单明暗映射作为更清楚的开发对照。它可以解释上轮部分响应数值，仍无法解释未编辑参考的压暗，也没有消除跨场景配对拟合的失效。

这些是同一构建中受控的作者样式渲染。作者发布成片可能有额外曝光和遮罩设置。保留两种原生结果，停止把双明暗映射作为映色偏色的主因。当前没有满足开发验收的自动候选。 [作者公开说明](https://discuss.pixls.us/t/a-style-of-presets-to-share/30053) · [上一轮配对重放](2026-12-05-leniwiec-paired-replay.md)

## 复现

正反序两遍用时 80.19 和 82.84 秒。15 张 PNG 逐字节一致，另四张 darktable 原生 PNG 逐像素一致，ICC 色彩配置中的生成时间不同。重新读取落盘图独立复算 24 套目标、方法和测区的读数。既有评分测试 4 项通过。

复用[原生显影环境](2026-12-05-leniwiec-film-stock.md#范围与复现)、原生开关 `leniwiec-film-stock-20261205-a` 及配对回执 `leniwiec-paired-replay-20261205-final-a`。使用映射后的 ASCII 盘符和未占用的运行目录。代码会核对已有回执、照片、样式、显影工具和模型的身份。

~~~powershell
$b = 'W:/'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
$cli = "${b}darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
& $py "$r/probe_leniwiec_single_mapper.py" $b $cli "${b}leniwiec-single-mapper-recheck-a"
& $py "$r/probe_leniwiec_single_mapper.py" $b $cli "${b}leniwiec-single-mapper-recheck-b" --reverse
& $py -m unittest -q test_warmth_development_workbench
~~~

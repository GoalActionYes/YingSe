# 同一胶片样式在两个场景中的原生对照

在两张已用的实拍人像 RAW 上分别关闭和开启 Leniwiec 公开分享的 Film Stock 样式。两张显影图互为目标和参考，用映色 1.3、13 号分别按 80% 强度走正常 PNG 导出。把 13 号成片向目标原片减半混合作对照。样式由 darktable 5.6.2 逐模块实际渲染，开关图及目标开态只用于离线验证。映色每次只收到目标原片和一张参考图。 [作者帖子与样式](https://discuss.pixls.us/t/a-style-of-presets-to-share/30053) · [事前协议](../../experimental/adaptive-reference-20261113/leniwiec-film-stock-protocol.md)

## 整图结果

关态误差衡量未加样式的跨场景参考使目标原片改变了多少。差分误差衡量参考开关造成的成片变化与已知样式变化相差多少。两项门槛均为 3 RGB8。风格幅度沿预期方向投影，通过范围为 75% 至 125%。

| 目标与方法 | 关态误差 | 开态误差 | 差分误差 | 预期风格幅度 |
| --- | ---: | ---: | ---: | ---: |
| 暗场人像，1.3 | 12.19 | 20.90 | 11.92 | 14.0% |
| 暗场人像，13 号 | 17.40 | 18.93 | 8.79 | 36.5% |
| 暗场人像，13 号减半 | 8.74 | 14.64 | 9.56 | 18.3% |
| 白砖墙人像，1.3 | 43.67 | 43.38 | 10.70 | 23.8% |
| 白砖墙人像，13 号 | 42.00 | 49.69 | 13.99 | 54.5% |
| 白砖墙人像，13 号减半 | 20.90 | 26.44 | 11.31 | 27.4% |

原样式在暗场和白砖墙两张目标的整图变化为 12.16 和 10.80 RGB8。三种方法在两张图上都未通过整图门槛。白砖墙人像在未加样式的暗场参考下就明显变暗。切换到有样式参考后，13 号能带出一定冷色变化，整图误差由关态的 42.00 增至开态的 49.69 RGB8。减半缓和关态的变暗，风格响应也从 54.5% 降至 27.4%。这说明这组反例需要同时处理参考原场景的影响和风格本身。 [本机成片对照](../../outputs/adaptive-reference-20261113/leniwiec-film-stock-20261205-a/compare.png) · [数值与文件身份](2026-12-05-leniwiec-film-stock-evidence.json)

## 范围与复现

两张原生开关图的梯度余弦分别为 0.9524 和 0.9868，均通过配准。暗场图与旧测区底图的梯度余弦为 0.8967，低于 0.90。白砖图与旧测区底图横向位移为 1.0406 像素，超过 1 像素。肤色和浅色区均保留缺测，这轮只报告整图读数，无法判断该样式下的分区画质是否改善。

正反序两遍分别用时 73.5 秒和 73.2 秒，21 张 PNG 逐字节一致。另四张 darktable 原生 PNG 逐像素一致，ICC 色彩配置的生成时间随运行变化。每遍四张同图对照逐像素保持，另从输出像素复算 12 套整图读数。既有评分测试 4 项通过。

Windows 命令行启动未读取作者文件。复现脚本把原样式的参数按 5.6.2 结构写入独立临时库，由原命令行按名称追加。渲染日志确认两个开态都有八个作者模块实例。默认显影的 Sigmoid 在两态均启用，原样式自带 Filmic。作者展示可能有额外逐图调整，这批图仅代表本机的固定追加流程。 [原版样式载入逻辑](https://github.com/darktable-org/darktable/blob/release-5.6.2/src/common/styles.c) · [原版命令行导出逻辑](https://github.com/darktable-org/darktable/blob/release-5.6.2/src/cli/main.c)

说明里的两张照片来自已投入开发的 Signature Edits 原件。只在本机保留照片、样式及完整成片。以固定样式作为控制条件能复现现有双图算法的失效。后续若要区分「参考场景的明暗」与「样式的明暗」，需先取对本轮原生显影有效的测区，以及对照两张图中实际可对应的影调。当前没有形成新版候选，正式评估继续保留原门槛。 [Signature Edits 使用条款](https://www.signatureedits.com/free-raw-license-terms/)

复现使用[既有评分环境](2026-12-04-skin-neutral-relative-cue.md#本机复现)。两张 RAW 和作者样式的身份由脚本核对。运行前把本机的研究输出目录映射为一个空闲的 ASCII 盘符，避免当前 Windows darktable 构建误读中文路径。两次运行分别使用新目录。

~~~powershell
$base = 'W:/'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
$cli = "${base}darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
& $py "$r/probe_leniwiec_film_stock.py" $base $cli "${base}leniwiec-film-stock-recheck-a"
& $py "$r/probe_leniwiec_film_stock.py" $base $cli "${base}leniwiec-film-stock-recheck-b" --reverse
& $py -m unittest -q test_warmth_development_workbench
~~~

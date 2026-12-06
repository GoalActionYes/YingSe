# 用肤色估计整图调色，白背景仍会染青

公开参考匹配器在 Gros 人像组能传来暖调。把暖调幅度与剪映预览对齐后，脸颊的青光偏色比映色课程版 100% 略大，白背景的青偏约为课程版的三到六倍。两组作者暖调重放和无人色表也未过预先固定的门槛。该默认配置留作外部基线，结束产品接入评估。 [事前协议](../../experimental/adaptive-reference-20261113/open-reference-match-protocol.md) · [本机并排图](../../outputs/adaptive-reference-20261113/open-reference-match-20261207-a/comparison.png)

## 人像和无人色表

| 第 1 秒的同一区域 | 剪映 80 原生预览 | 映色课程版 100% 成片 | 公开估计器 70% |
| --- | ---: | ---: | ---: |
| 暖调带来的双颊平均变化 | 10.47 | 10.26 | 10.82 |
| 青光带来的双颊平均冷偏 | 13.40 | 35.21 | 37.76 |
| 左白背景的冷偏 | 5.40 | 9.93 | 30.16 |
| 右白背景的冷偏 | 4.81 | 5.07 | 29.91 |

单位为 8 位 RGB 码值，表内取各区域的红减蓝变化。公开估计器最接近的 70% 是离线 RGB 混合强度。11 档中仅 60% 和 70% 达到 2 RGB8 的暖调差门槛，两档的脸颊及白背景冷偏均超过限制。剪映对照来自留存的原生预览。 [课程版和剪映的当前对照](2026-12-07-current-course-vs-jianying.md)

无人色表的暖色参考中，公开工具将 38.79% 的采样像素归为肤色，触发了全图调色参数的肤色采样门槛。用固定的默认配置渲染，成片距离参考的平均绝对误差为 10.13 RGB8，课程版为 1.62，剪映成片为 10.53。这是颜色分类将色块识为肤色的实测反例。人像组的青光和加暖参考均触发同一个估计模式，切换肤色门槛无法解释这组白背景的结果。人像和色表的同图检查均逐像素一致。

## 作者暖调参考

| 参考 → 目标 | 13 号整图误差 | 公开估计器整图误差 | 公开估计器脸部误差 | 公开估计器浅色区误差 |
| --- | ---: | ---: | ---: | ---: |
| 1831 → 0804 | 15.20 | 24.23 | 14.22 | 9.59 |
| 0804 → 1831 | 9.36 | 15.24 | 18.57 | 14.83 |

沿用 80% 输出及目标已知的正 25 成片，仅在离线评分时读取目标成片和区域。误差单位为 RGB8，固定上限为 3。把参考从原版切至作者加暖版，公开工具生成的方向在两个目标的整图投影仅为 −4.0% 和 16.8%，远低于 75% 下限。两边的原版和加暖参考都通过肤色采样门槛。开发图、切换结果和失败读数全部保留。 [作者成片来源和既有对照](2026-12-03-repid-shared-temperature-replay.md) · [数值和哈希](2026-12-07-open-reference-match-evidence.json)

## 结论与复现

这一轮排除了直接采用默认的肤色统计全局映射。两幅参考进入同一种估计模式，外部基线仍无法区分有意暖调和现场灯色。下一轮要验证新的拍摄或编辑线索是否提供了这一信息。已有同机位方案要求光色变化、脸颊和浅色物达到预设强度和覆盖重合线，再以未编辑和真实编辑两种状态测试。这里的三个真人开发方向不能替代正式独立评价。 [实拍准入与时耗](2026-12-06-current-release-audit.md#下一轮的前置条件与时间)

实验运行 MIT 仓库固定提交的原始估计代码，仅把 DRX 写文件函数替换为空实现，读取返回的增益和偏移，在 sRGB 码值上限幅和量化。对照结果适用于该公开代码与本地像素适配，达芬奇原生调色仍待实际测试。运行使用 Node 24.22.3、Sharp 0.34.5 和 libvips 8.17.3。参考 Agency Agents 的 Evidence Collector，将并排图和逐区像素复算一并留档。正反序的 29 张输出、并排图及记录逐字节一致。另从落盘像素复算 11 项肤色和作者误差读数。 [上游代码](https://github.com/samuelgursky/davinci-resolve-mcp/blob/b2a98e803240dfba9277e47c0a6244380804e204/resolve-advanced/server/match-to-reference.mjs) · [Evidence Collector](https://github.com/msitarzewski/agency-agents/blob/main/testing/testing-evidence-collector.md)

依赖可在本机输出目录隔离准备。下载保留原字节的文件及许可证，两个写文件空实现只供这一试验。运行使用已存在的研究环境及既有对照成片。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$source = 'https://raw.githubusercontent.com/samuelgursky/davinci-resolve-mcp/b2a98e803240dfba9277e47c0a6244380804e204'
$deps = Join-Path (Resolve-Path -LiteralPath $base) 'open-reference-match-deps-new'
New-Item -ItemType Directory -Path $deps -ErrorAction Stop | Out-Null
Invoke-WebRequest -Uri "$source/LICENSE" -OutFile "$deps/LICENSE"
foreach ($name in @('match-to-reference.mjs', 'skin-match.mjs', 'node-provenance.mjs', 'safe-path.mjs', 'host-path.mjs')) {
    Invoke-WebRequest -Uri "$source/resolve-advanced/server/$name" -OutFile "$deps/$name"
}
'export async function generateAssertedAffineDRX() {}' | Set-Content -LiteralPath "$deps/contrast-normalize.mjs" -Encoding utf8NoBOM
'export async function generateAssertedGainDRX() {}' | Set-Content -LiteralPath "$deps/exposure-level.mjs" -Encoding utf8NoBOM
npm.cmd install --prefix "$deps" --cache "$deps/npm-cache" --registry=https://registry.npmjs.org --ignore-scripts --no-audit --no-fund --save-exact 'sharp@0.34.5'
if ($LASTEXITCODE -ne 0) { throw 'Could not prepare Sharp' }
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 'experimental/adaptive-reference-20261113/probe_open_reference_match.py' $base $deps "$base/open-reference-match-new-a"
& $py -X utf8 'experimental/adaptive-reference-20261113/probe_open_reference_match.py' $base $deps "$base/open-reference-match-new-b" --reverse
~~~

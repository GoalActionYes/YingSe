# 同款 Portra 400 显影在三个实拍场景上的出片对照

2026-12-04。找到三张原片在同一显影器中的公开前后版本，并完成六个跨场景方向的正常出片。1.3、13 号和 13 号固定减半各为 **0／6 方向完整通过**。夜景作为参考时，13 号在花卉目标的亮近中性色上产生了反向风格变化。 [事前协议与裁切校正记录](../../experimental/adaptive-reference-20261113/redlamp-portra-gallery-protocol.md) · [数值与文件哈希](2026-12-04-redlamp-portra-gallery-evidence.json)

## 来源和事实边界

Redlamp 发布者用同一个 Portra 400 模拟配方处理山水、花卉及夜间街道三张照片。源是 Sony、Pentax 和 Canon 的实拍 RAW，作者清单逐份注明 CC0。公开对照中默认渲染和套用配方的结果来自同一张 RAW。配方还包含颗粒、光晕和泛光。本次只取得作者公开的六格 JPEG，未读取三份 RAW。这组资料没有可测的人像肤色，分析限于整图及亮近中性色，不能把接触表或模拟配方当成摄影师的逐图成片、富士或柯达的原生色彩，也不能单独归因到暖调。 [作者生成器](https://github.com/pdcgomes/redlamp/blob/dfcd8f54f2ab6be0ec7b0b4e164ab6e740fc4b90/apps/RedlampCLI/Sources/FilmReadmeAssets.swift#L10) · [原片清单](https://github.com/pdcgomes/redlamp/blob/dfcd8f54f2ab6be0ec7b0b4e164ab6e740fc4b90/research/look-dev/manifest.json) · [发布板](https://github.com/pdcgomes/redlamp/blob/dfcd8f54f2ab6be0ec7b0b4e164ab6e740fc4b90/docs/images/film/look-portra-400.jpg)

原板 1272×566，324,691 字节，Exif 标为 sRGB，内嵌 ICC 为空。首轮从 JPEG 像素估算分隔行，原稿上下裁切相差 1 像素，导致三组都拒绝。作者源码给出 420×280 单格和 6 像素间隔。改按其坐标裁四周各 6 像素，得到 408×268 裁片。三组均达到原有全图、四象限和关键点门槛。关键点的第 90 百分位移为 0.226–0.427 像素，三个跨场景错配全被拒绝。首次结果与修正结果都保留，准入门槛未改。 [几何回执](2026-12-04-redlamp-portra-gallery-evidence.json)

## 成片说明

两版均通过正常上传、分析和 PNG 导出，80% 强度。程序只读取另一场景的一张参考和目标默认渲染。目标自己的 Portra 成片只用于事后评分。下表为 13 号结果，误差单位为 RGB8。响应比较同一目标在参考开、关时的成片变化，100% 表示这项变化在预期方向上的幅度相同。

| 方向及测区 | 关态偏离目标原色 | 开态相对预期成片误差 | 参考开关的有效响应 |
| --- | ---: | ---: | ---: |
| 夜景 → 花卉，亮近中性色 | 6.62 | 10.26 | −99.9% |
| 夜景 → 山水，亮近中性色 | 18.52 | 11.82 | −67.7% |
| 花卉 → 山水，亮近中性色 | 9.47 | 9.51 | 95.7% |
| 花卉 → 夜景，整图 | 5.45 | 5.32 | 15.7% |

花卉作参考时，13 号在山水亮近中性色上保住了接近预期的方向和幅度，但默认参考已使该区域偏离原色 9.47，最终仍超线。减半对照的该区域关态偏离为 4.75，风格响应降至 48.0%。夜景的亮近中性色只占 28 像素，低于既定 64 像素。夜景两方向仅描述整图可测结果，整图本身也未过线。素材保留为开发回归，尤其适合比较未来候选是否兼顾风格和默认参考引起的偏色。独立评价、人物肤色和视频仍需相应证据。 [本机正常出片对照](../../outputs/adaptive-reference-20261113/redlamp-portra-gallery-author-a/compare.png)

## 验证

按正反序得到 24 张正常成片、6 张逐像素保持的同图输出，以及裁片、标准成片、减半对照和总图。55 件固定 PNG 逐文件一致，两次 HTTP 回执解析后一致。两遍耗时 27.42 秒和 27.30 秒。独立重裁六格，从成片复算 30 个可测的版本与区域组合，另核对六个夜景亮近中性色记录均因像素不足而缺测。

沿用[正常工作台环境](2026-12-04-photonica-gallery.md#复核与接续)，将固定 JPEG 放在本机素材目录，从仓库根运行。图像只保留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$driver = 'experimental/adaptive-reference-20261113/probe_redlamp_portra_gallery.py'
$python = '.tools/adaptive-env/Scripts/python.exe'
$source = "$base/redlamp-portra-source-20261204/look-portra-400.jpg"
& $python $driver $source "$base/redlamp-portra-recheck-a"
& $python $driver $source "$base/redlamp-portra-recheck-b" --reverse
& $python $driver $source "$base/redlamp-portra-recheck-initial" --legacy-grid
~~~

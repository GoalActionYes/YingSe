
# 这批 JPEG 的 EXIF 小预览没有保留可用的编辑前颜色

18 张已知编辑的 JPEG 中，有 11 张包含可解码的 EXIF JPEG 小预览。11 张预览的颜色都更接近版内成片，和早期版本均未达到预先固定的相似度条件。没有一张可用于提取编辑前后变化，停止把这批无签名 EXIF 预览用于重放。 [事前协议](../../experimental/adaptive-reference-20261113/reference-exif-thumbnail-protocol.md) · [本机对照图](../../outputs/adaptive-reference-20261113/reference-exif-thumbnail-20261204/thumbnail-compare.png) · [数值与文件身份](2026-12-04-reference-exif-thumbnail-evidence.json)

## 可见差异和产品意义

此前的 JPEG 文件谱系标识未能连接十对原片。普通 EXIF 的 IFD1 可以带真实像素，读取对象不同于文件编号和签名清单。这里取 10 对历史档案中的早期、较晚版本，再加入 WIFS 正式发布同一拍摄场景的 12 张文件。WIFS 的同画面发布前、Facebook、Telegram 和 X 文件是在分享、下载后再编辑。四种版本只能说明同一画面的预览处理，不能当成四次独立拍摄。 [已固定的十对文件谱系](2026-12-03-reference-document-lineage.md) · [作者发布步骤](2026-12-03-social-reference-preset.md) · [CIPA EXIF 预览字段](https://www.cipa.jp/std/documents/e/CIPA_DC-X008-Translation-2016-E.pdf#page=43)

对全部 32 个文件核对 SHA-256 或固定发布的长度与 Git blob。JPEG 预览使用标准 EXIF 主段内的数据边界独立提取，然后对齐方向和缩放到同一尺寸。预览未携带自身 ICC 的，按 sRGB 作为离线测量假定。只有短边至少 128、纵横比差不超过 1%、对早版误差不超过 3 RGB8、比成片至少近 1 RGB8 且通过既有位置核验，才允许把这批预览用于下一步配对开发。

| 来源 | 已知编辑文件 | 含小预览 | 色差更接近较晚版 | 达到编辑前预览门槛 |
| --- | ---: | ---: | ---: | ---: |
| Commons 历史人像 | 3 | 3 | 3 | 0 |
| REPID、另外两个作者暖版及雪景 | 7 | 0 | — | 0 |
| WIFS 两款预设、四个文件版本 | 8 | 8 | 8 | 0 |

例如 WIFS 的 Facebook 电影预设小图与较早版差 28.14 RGB8，与较晚版差 3.08。Commons 的 Baccarin 公开人像相应为 41.04 和 4.37。11 张相对较晚版中最小误差也略高于 3，因此只报告「测量更近」；无法在这一严格条件下证明预览逐像素对应较晚成片。14 张未改版本不产生编辑前触发；210 个另配早期图的异内容检查同样无触发。

同一 WIFS 样片中的 C2PA 签名父项与 EXIF 预览是两个来源。此前可读的父项在相同测量中离公开早期原图只有约 1.59–1.70 RGB8，仍受官方清单未信任该批签发者的限制。EXIF 结果说明无签名小图无法填补这个缺口。由编辑器生成的小预览是否更新，与它有无独立身份和时间证据需要分别验证。 [C2PA 父项独立对照](2026-12-04-social-signed-edit-profile.md)

## 复核和接续

五个合成控制分别验证保留旧图、随编辑更新、原片无变化、越界字段和缺预览。两遍实际样本核查分别耗时 20.61 和 18.71 秒，报告字节一致。独立以 JPEG 段长和 TIFF IFD 链重读 17 张真实小图的字节，再从像素复算 22 项距离。没有满足折成实际迁移对照的来源门槛，因此此轮只有普通参考预览证据，没有模型或软件变更。

后续应优先使用真实设备或作者提供的可验证前后图，直接检验普通双图候选能否保住需要的脸色和浅色；现有文件缩略图不进入训练或额外输入流程。实际成片、原文件和元数据只保留本机。复用原素材和依赖，从仓库根选择新 JSON 目标。

~~~powershell
$b='outputs/adaptive-reference-20261113'
$e='experimental/adaptive-reference-20261113'
$env:PYTHONPATH += ";$b/reference-signed-parent-source/site"
$py='./.tools/adaptive-env/Scripts/python.exe'
$driver="$e/probe_reference_exif_thumbnail.py"
& $py $driver $b "$b/reference-exif-thumbnail-recheck-a.json"
& $py $driver $b "$b/reference-exif-thumbnail-recheck-b.json" --reverse
~~~

Python 环境沿用[原生光晕工作台](2026-12-04-lumiere-halation-bound.md#复核与复跑)。此处使用 Pillow 的 IFD1 解析和原先的色彩解码及配准，所有运行在本机。

# 同一人修过三张肖像，改色仍不能直接跨场景重放

取得三组真实人像的编辑前后图。三张参考各自的留出区拟合误差都小于 3 RGB8，学到的变化套到不同场景的目标时，三组均未过线。一组比 1.3、13 号和固定减半更接近真实编辑，但几乎没有做出目标最需要的脸部调整。另两组整图误差都大于两个现有工作台。这次有编辑者实际调好的目标成片，可同时看到脸部漏调与背景误染。停止把这三组肖像校色视作可迁移的固定配方。[事前协议与素材许可](../../experimental/adaptive-reference-20261113/commons-authored-portrait-replay-protocol.md)

## 三张照片的实际出片

三张照片分别来自赛场、电影首映与会展。同一位编辑者 WikiPedant 记录了肤色、明暗、阴影或反光调整。每对参考使用已经登记的早期版本和编辑版本，目标换成另一张照片。两工作台都走导入、分析和 PNG 导出，强度 80%，默认手动参数。1.3 使用全局路径，13 号使用空间网格。固定减半只将目标和 13 号成片在编码 RGB 域混合。离线重放从参考的编辑前后图拟合三次颜色变换，再作用到目标原图。目标作者成片按相同 80% 混合，仅供出片后的评分。所有输入长边归一到 768 像素。Baccarin 编辑前的文件无嵌入 ICC，按 sRGB 解码，其他五份使用嵌入 ICC。[本机并排成片](../../outputs/adaptive-reference-20261113/commons-authored-portrait-run-a/compare.png)

| 参考 → 目标 | 目标原图 | 1.3 | 13 号 | 13 号减半 | 编辑重放 | 参考拟合 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 首映 → 赛场 | 1.08 | 28.47 | 15.34 | 8.14 | 4.80 | 1.79 |
| 赛场 → 会展 | 32.69 | 16.82 | 21.52 | 26.95 | 30.29 | 2.66 |
| 会展 → 首映 | 2.00 | 26.26 | 19.69 | 10.15 | 22.47 | 1.23 |

单位为 RGB8 平均绝对误差。前五列对目标作者成片的 80% 版本计分，末列对参考作者成片的留出空间块计分。各角色及其余区域分数保留完整。[数值与身份摘要](2026-12-02-commons-authored-portrait-replay-evidence.json)

赛场人像主要需要处理脸部阴影。目标原图整图误差只有 1.08，脸部却是 17.26。重放后的浅色区误差从减半基线的 5.91 降到 2.54，脸部仍有 17.45 误差，编辑响应近零。会展人像的编辑覆盖脸和环境。浅色区的预期亮度中位增加 52.00 码值，重放只增加 0.79。会展的修改直接用于首映人像时，浅色区误差为 39.65，重放给脸部增加约 34 码值亮度，参照的作者修改只增加约 4 码值。浅色区是自动从远离脸部的低饱和亮像素取样，包含浅色物体，不能直接称为白墙测量。首映图中肉眼也能看见重放过度提亮高光。两版各三份同图导出均逐像素保持。

## 对下一阶段的判断

这是三个真实编辑端点，且来自不同拍摄。同一位编辑者有时局部调整肤色，有时同时提亮脸和环境，修订记录没有共同暖调说明。参考拟合误差低只能说明这次变换可以在该参考上近似重放。目标失败还可能来自编辑意图、拍摄内容和全局颜色映射的表达限制，现有结果无法分别归因。该轮排除了把「同一人修过」当作同一调色配方的做法，后续仍要找明确共用风格要求、保留各场景目标成片的材料。已查到摄影师发布的跨场景暖色前后对照，展示页说明共用配方并先逐图校正曝光，展示成片的使用许可仍缺单独确认，因此尚未纳入测试。[作者暖色示例](https://lightroom-tools.com/presets) · [现阶段方向](2026-12-02-cross-scene-portrait-direction.md)

## 复现

六份源 JPEG 共 13,112,669 字节。三张文件页和公开 API 的版本、尺寸及 SHA-1 均核对，源文件只留本机。下载遇到 HTTP 429，保留已核验文件，按公开等待时间重试后补齐原定版本。权限、版本日期和分组见事前协议。本机源目录为 `outputs/adaptive-reference-20261113/commons-authored-portrait-source-a`，包含六份原件和 API 派生 `manifest.json`。清单每行记配对代号、前后状态、文件名、下载 URL、修订号、尺寸、文件尺寸与 SHA-1。可用 Wikimedia Commons API 的 `imageinfo` 历史按摘要重新定位原件。全部下载和生成物均留在本机。

两遍出片分别用时 34.12 和 35.20 秒，46 张 PNG 及完整汇总一致。另从落盘 PNG 复算 96 项整图及区域结果，核对 6 份同图导出，并查验两份分阶段出片回执。EGM 建议将目标成片隔离落实到逐对输入，新增回执先固定普通和离线出片。目标成片在别组可作为参考，当前配对出片函数只接收参考前后和目标原图。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$python='./.tools/adaptive-env/Scripts/python.exe'
$script='experimental/adaptive-reference-20261113/probe_commons_authored_portrait_replay.py'
& $python $script "$base/commons-authored-portrait-source-a" "$base/commons-authored-portrait-replay-new"
~~~

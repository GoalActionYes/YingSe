# Classic Chrome 跨场景成片对照

2026-12-03。本轮检查一种常见相机风格在不同画面中能否作为同一个可迁移的编辑。将参考从同画面的默认 Provia 换成 Classic Chrome，固定目标、强度和其余软件设置。这样既能看到默认参考带来的场景底色，也能看到切换风格后增加了多少预期变化。先前 CAM16 对照使用同一项明示参数，本轮考察作者公开发布、名称相同的相机风格。[事前协议](../../experimental/adaptive-reference-20261113/fuji-classic-chrome-protocol.md)

## 素材如何进入比较

最初找到的 Commons 两组各有真实 X-S20 原尺寸 JPEG 和匹配的胶片模拟标记。邮筒两张相差 17 秒，厂区两张相差 27 秒，厂区快门也由 1/680 秒改为 1/640 秒，相机均使用自动白平衡。因此这四张用于核验文件来源，未用于逐像素评分。Commons 图作者为 Ziko，许可为 CC BY-SA 4.0。[邮筒标准版](https://commons.wikimedia.org/wiki/File:2025-01-23_DRU_Brievenbus_Fujifilm_Simulation_01_PROVIA_STANDARD.jpg) · [邮筒风格版](https://commons.wikimedia.org/wiki/File:2025-01-23_DRU_Brievenbus_Fujifilm_Simulation_04_CLASSIC_CHROME.jpg) · [厂区标准版](https://commons.wikimedia.org/wiki/File:2025-01-23_DRU_Industriepark_Fujifilm_Simulation_01_PROVIA_Standard.jpg) · [厂区风格版](https://commons.wikimedia.org/wiki/File:2025-01-23_DRU_Industriepark_Fujifilm_Simulation_04_CLASSIC_CHROME.jpg)

进入出片比较的有四组网页 JPEG。Take Kayo 的香港蓝墙和厂房街景使用 GFX 50S，作者说明每组由同一原画面应用各项模拟。两组的捕获时间和曝光各自一致。另一对方向用 Alan Winslow 的户外人像与 hisway306 用 X Raw Studio 发布的樱花照片。四组的工作尺寸长边均为 768，全图梯度相关为 0.985–0.999，全图和四个象限的最大轴偏移为 0.506 像素。三位发布者按三个来源记录，香港两图归同组。这是开发对照，发布文件处理可能不同，也未取得四组 RAW 和完整配方。[香港街景发布](https://fujilove.com/new-firmware-hack-classic-negative-photos-from-2017/) · [厂商人像](https://www.fujifilm-x.com/en-gb/learning-centre/improve-your-portraits-with-these-unique-looks/) · [樱花对照](https://blog.hisway306.jp/entry-2018-04-10-080000#X-Raw-Studioによる現像結果)

公开的四张风格参考中，只有厂房街景 JPEG 仍含可读的 Classic Chrome 标签。香港另一组保留了部分相机信息。人像和樱花的发布文件没有可读的相机拍摄信息。这个比例只反映本次拿到的四张图。

## 实际出片

两版均走正常上传、分析和 PNG 导出。目标只用标准图，参考按风格关和开各跑一次，强度 80%，手动设置为默认。目标的风格图只用于计算离线预期。下表的误差单位为 RGB8。增量是把两次导出相减后，沿预期变化方向保住的比例。

| 测量区域 | 1.3 参考关误差 | 13 号参考关误差 | 13 号参考开误差 | 13 号增量 |
| --- | ---: | ---: | ---: | ---: |
| 香港蓝墙目标的亮近中性色 | 11.11 | 7.44 | 9.81 | −2.5% |
| 香港厂房街景目标的亮近中性色 | 15.63 | 20.57 | 14.77 | 279.6% |
| 户外人像目标的脸部皮肤 | 17.77 | 13.32 | 12.57 | 33.1% |
| 樱花目标的亮近中性色 | 45.36 | 12.52 | 15.42 | −5.0% |

每版的四次同图导出逐像素保持。1.3、13 号及由 13 号成片推导的半强度对照，在四个方向均未同时满足整图和所有必测区域的关闭、开启和增量门槛。人像的测量集为原图中被现有模型高置信度判为脸部皮肤的 759 像素。这里 13 号比稳定版少一些偏色，但与预期肤色仍相差 12.57，半强度把新增风格响应进一步压到 16.7%。[本机人像成片](../../outputs/adaptive-reference-20261113/fuji-classic-chrome-v1/portrait-compare.png)

离线控制直接向算法提供参考前后两张图。两个香港参考在原图留块中误差为 0.75 和 1.46，重放到另一张香港图时整图误差升到 9.19 和 4.79，亮近中性色分别为 12.61 和 10.62。以樱花作供体时，参考内部误差已到 3.47，按协议停止重放。反向使用人像作供体，内部误差 2.27，重放到樱花整图误差 4.38。四个方向均未通过离线门槛。是否由不同发布处理、颜色覆盖不足或相机配置的场景相关行为引起，本轮无法分开。[本机厂房街景重放](../../outputs/adaptive-reference-20261113/fuji-classic-chrome-v1/hk-metal-paired-compare.png) · [全部结果与指纹](2026-12-03-fuji-classic-chrome-evidence.json)

因此结束这批照片的同名风格共用一份全局映射的路线，也不以四张网页图的标签覆盖率推断所有用户素材。将四个比较保留为已用开发回归。后续候选应同时检查底色偏移和真实风格响应，遇到仅通过降低强度的结果时继续保留退化记录。本轮没有软件候选，也没有进入独立人评或视频验收。

## 复现

按脚本中的 URL、文件名和 SHA-256 准备八张原始网页 JPEG，沿用项目现有研究环境。两次倒序运行的 24 张工作台成片与其他 PNG 均逐文件一致，共核对 55 个文件（含数值报告）。导出收据的条目顺序随运行方向改变，解析后的字段一致。原图、实际成片、权重和运行环境均保留本机。[验证脚本](../../experimental/adaptive-reference-20261113/probe_fuji_classic_chrome.py) · [现有环境](2026-12-03-pd1-cam16-export-boundary.md#复现)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$script='experimental/adaptive-reference-20261113/probe_fuji_classic_chrome.py'
& .tools/adaptive-env/Scripts/python.exe $script "$base/fuji-published-pairs-20261203" "$base/fuji-classic-chrome-v1"
& .tools/adaptive-env/Scripts/python.exe $script "$base/fuji-published-pairs-20261203" "$base/fuji-classic-chrome-v1-reverse" --reverse
~~~

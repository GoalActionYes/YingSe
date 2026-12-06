# SmartPortraits 演示不能用作固定机位的换灯对照

作者的公开演示能完整解码。选取左侧连续 RGB 人像较接近正脸的第 96–120 帧，24 对相邻帧的整图原位梯度相关均低于 0.60。最高为 0.520，最佳位置仍向左偏一像素。没有一对进入脸颊和浅色物的颜色测量。原始录像、闪光时间戳和相机设置也未取得。 [采集论文](https://arxiv.org/abs/2204.10211) · [官方演示](https://mobileroboticsskoltech.github.io/SmartPortraits/) · [事前协议](../../experimental/adaptive-reference-20261113/smartportraits-clip-intake-protocol.md)

## 取件与范围

- SmartPortraits 用手机绕静止被摄者拍摄，记录周期闪光和闪光时间戳。论文记录被摄者同意纯学术公开。作者仓库保留一个演示文件，正式数据入口指向 Nextcloud。直连未能解析主机名，经已有代理也未完成 TLS 握手。此次仅获取项目页直接提供的演示文件，浏览站保留版权，文件和肖像画面留本机。 [作者下载说明](https://mobileroboticsskoltech.github.io/SmartPortraits/download/) · [发布仓库](https://github.com/MobileRoboticsSkoltech/SmartPortraits)
- 另外核对到 CML 2018／2019 的真人钨灯和 LED 比较，作者记载使用同一钨灯白平衡预设。作者的 RAW 链接跳到 MyAirBridge 首页，未列素材目录。公开视频旁没有核验到下载入口。此来源仅保留资料链接。 [CML 拍摄与原始文件入口](https://cmltests.net/Skin%20Tungsten%20V%20LED.html) · [作者公开视频](https://vimeo.com/363241953)
- 演示 2,864,506 字节，Git blob 与发布仓库相符。从 GitHub Raw 及 API 下载超时后，通过作者主页相同发布件取到。FFmpeg 全部解码成功。单流 VP9 尺寸 1280 × 576、24 fps，378 帧、15.75 秒。左半为 RGB，右半为彩色深度。量化只使用左半。 [本机时间联系图](../../outputs/adaptive-reference-20261113/smartportraits-public-preview-20261206/timeboard.png) · [来源身份与数值摘要](2026-12-06-smartportraits-preview-evidence.json)

## 对位结果

用定时联系图定位正脸时段，然后在第 108 帧固定两个眼部地标与浅色打印机盖的角。最接近的一对是第 116→117 帧，整图零位 0.520，左右眼为 0.728、0.681，打印机角为 0.735。打印机角原位通过。整图的最佳对位向左一像素，两只眼睛则都向右两像素，无法用同一个平移量校正。此次排除的是这段有相机运动、缺少闪光时间戳的官方演示。原始素材能否借拍摄轨迹获取更适合的诊断，取决于发布方是否恢复下载。本轮没有确证任何一对为同灯复拍或真实换灯方向。

两遍交换比较顺序，25 张左侧 RGB 图和 JSON 共 26 件逐字节一致。另直接重读落盘 PNG，独立复算 24 对整图零位相关及最高分。继续优先找有明确曝光和白平衡、可获取三档原片的固定机位拍摄。本轮未生成或选型调色候选。 [既有同灯复拍入口](2026-12-06-warm-capture-repeat.md)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$research = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$research;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OMP_NUM_THREADS = '2'
$env:OPENBLAS_NUM_THREADS = '2'
$py = '.tools/adaptive-env/Scripts/python.exe'
$source = "$base/smartportraits-public-preview-20261206/RGBDepth.webm"
& $py -X utf8 "$research/probe_smartportraits_preview.py" $source "$base/smartportraits-repro-a"
& $py -X utf8 "$research/probe_smartportraits_preview.py" $source "$base/smartportraits-repro-b" --reverse
~~~

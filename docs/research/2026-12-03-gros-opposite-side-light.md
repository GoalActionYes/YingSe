# 恢复了真人同色侧灯取样，固定双颊测法未通过准入

2026-12-03。恢复 Mendeley 原第 1 版档案的范围读取，取得 11 月 21 日事前锁定的六张照片。三位既有开发人物各保留一张角度 2 和一张角度 6，取同一正面姿势组、无帽无眼镜、约 3200 K 暖灯档。照片显示左右受光显著改变。固定脸颊框和曝光范围在这种强侧光下无法同时满足资格，三组均没有进入预设开关测试。[旧计划与停止位置](2026-11-21-multilum-lateral-cue.md) · [锁定协议与实现](../../experimental/adaptive-reference-20261113/gros-side-light-intake-protocol.md)

## 新取得的实拍对照

公开归档仍为 7,701,332,033 字节，ETag 为 `c05296a92d0d90d51d1c26002fb0c957-1469`。先确认指定末尾 32 字节返回 HTTP 206，再沿用旧目录取每组按相机编号排序的第一张。六件原始 JPEG 共 27,847,273 字节，实际 ZIP 成功读取 27,965,072 字节，用时约 80.2 秒。原片逐件核对长度、ZIP CRC、SHA-256 与完整解码。全部为 Canon EOS REBEL T2i、f/8、ISO 800、自动白平衡。01 两档均为 1/80 秒，02 均为 1/100 秒，03 分别为 1/100 与 1/80 秒。角度标签来自固定成员组。现场反射光和自动白平衡的实际增益仍未知。[固定版数据与 CC BY 4.0](https://data.mendeley.com/datasets/bpy24trj6s/1) · [作者采集坐标和照明说明](https://pmc.ncbi.nlm.nih.gov/articles/PMC6321972/)

## 为什么保留照片，结束旧测法

| 原开发编号 | 角度 2 双颊有效像素，左／右 | 角度 6 双颊有效像素，左／右 | 人脸框对旧角度 4 的偏移，像素 |
| --- | ---: | ---: | --- |
| 01 | 0／607 | 572／40 | 29.73／28.32 |
| 02 | 0／616 | 594／0 | 两角度缺少可配对的框 |
| 03 | 419／810 | 840／479 | 30.59／缺少可配对的框 |

按既定规则，每侧至少需 256 个有效像素，框偏移至多 15 像素。独立复算确认，四张不足的脸颊都由暗通道低于 16 引起，登记双颊与两侧白幕的所有超界像素都在低端。六张的两处白幕各有 3,600 个有效像素。03 的两个侧灯在固定框中产生约 −2.77 和 +2.64 的左右亮度对数比，可见阴影方向反转。这个读数未通过脸框配对资格，仅保留作观察。检测框的偏移也可能受阴影影响，不能直接等同于同一解剖位置移动的距离。[本机 01 原图对照](../../outputs/adaptive-reference-20261113/gros-side-light-test-a/01-comparison.png) · [本机 03 原图对照](../../outputs/adaptive-reference-20261113/gros-side-light-test-a/03-comparison.png)

六张都没有同时通过位置和双颊覆盖条件。原方案按规则停止于入组，未渲染 Film B 或更改产品。照片保留作已有参与者的强侧光开发压力例。以后如有经单独验证的几何配准和低亮度信号检查，可用这组量化漏测和误染，仍不能将同一参与者的近邻照片拆成独立来源。

## 复现

用现有视觉环境运行，数据目录和结果目录必须未占用。两遍分析约 5.9 和 5.6 秒，6 张归一化为 768×512 的工作图、3 张对照图及 1 份报告均逐字节一致。独立复算原片哈希、6 张工作 PNG、24 个测区、暗端计数和可用框差。取件回执 SHA-256 为 `d04cdf45b13f3d8128ce844396db366e58bd0738391cf9ea4ef4a72cfd1fc7b6`，测量报告为 `de57b22ab8938f80c5f9c220224728f10b966fb4f245bd31ae3d09c1c3be43f7`。人物原片、工作图、对照及完整回执均留在本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$source = "$base/gros-side-light-input-recheck"
$script = 'experimental/adaptive-reference-20261113/probe_gros_side_light.py'
& ./.tools/adaptive-env/Scripts/python.exe $script $base $source --fetch
& ./.tools/adaptive-env/Scripts/python.exe $script $base "$base/gros-side-light-test-recheck" --source $source
~~~

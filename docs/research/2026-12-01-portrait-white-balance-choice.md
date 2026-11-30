# 一组明确偏好轻微暖色的真实人像参考

Pat David 发布的同一人像有三种白平衡显影。由白色窗框改按略带蓝的灰墙取样后，他选择了略暖的一版。两张关联 JPEG 在共同有效像素里亮度中位差约 +0.07 RGB8，红减蓝中位变化为 +3 RGB8。用这两张图分别作参考，13 号在另外两张目标上保留了可测的脸颊变暖，Gros 白幕的响应相对较弱。这组图加入开发对照，后续可用来检查防偏色处理是否也会抹掉有意暖调。[作者对取样的说明](https://discuss.pixls.us/t/an-open-source-portrait-mairi/220#white-balance-10) · [事前协议](../../experimental/adaptive-reference-20261113/portrait-white-balance-choice-protocol.md)

## 来源与准入

固定相机白平衡、白色窗框取样、灰墙取样三张 JPEG。窗框图的替代文字有歧义，按作者紧邻的正文和图下注释确定角色。三张合计 275,504 字节，均与各自 CDN 路径的 SHA-1 相符。原图同为 598×800，均无嵌入 ICC，按现有规则视作 sRGB。窗框与灰墙的亮度梯度余弦为 0.9963，平移约 0.001／0.019 像素，相位相关响应 0.8744。三张来自同一次拍摄，证据覆盖作者在显影中作出的选择。当前保留的是真实有意调色对照，换灯参考仍沿用另行登记的实拍组。作者文件只用于本机课程开发。[原作者许可](https://creativecommons.org/licenses/by-nc-sa/3.0/us/) · [已有真实换灯照片](2026-11-20-gros-portrait-light-intake.md)

窗框与灰墙有 89.14% 共同有效像素，线性 RGB 归一后的红蓝份额变化中位数为 +0.03295，超过事前固定的 +0.005。在一半参考图块中拟合三个显示空间通道增益，另一半得到 1.83 RGB8 平均绝对误差，保留窗框版的对照误差为 2.25。拟合得到红、绿、蓝增益分别为 1.000、1.000、0.908。该变换描述了同一张 JPEG 的部分差异。落到其他目标上再按 80% 强度合成，只用作跨图响应的离线量级对照。

## 两版实际出片

固定两张已用的人像与测区。每次普通工作台只读目标和三种显影之一，强度固定 80%，使用默认微调。下表在两个版本窗框和灰墙四张成片的共同有效像素上，比较灰墙参考减窗框参考时的 `R−B` 中位变化。Gros 两颊和两侧白幕、另一张的脸颊共同有效覆盖均为 100%。[本机 Gros 成片](../../outputs/adaptive-reference-20261113/portrait-white-balance-choice-a/gros.png) · [本机另一张人像成片](../../outputs/adaptive-reference-20261113/portrait-white-balance-choice-a/linus.png)

| 目标测区 | 稳定 1.3 | 13 号 |
| --- | ---: | ---: |
| Gros 左／右脸颊 | +1／+2 RGB8 | +3／+4 RGB8 |
| Gros 左／右白幕 | +2／+2 RGB8 | +2／+2 RGB8 |
| 另一张人像的脸颊 | +1 RGB8 | +4 RGB8 |

用不随线性曝光倍率变化的色度重新检查，13 号在三处脸颊分别为 +0.0198、+0.0206、+0.0209，变化同向。按离线增益对照的 `R−B` 方向计算幅度，13 号三处脸颊分别约 94%、98%、81%，两侧白幕约 36%、31%。这个对照的起点是未经调色的目标，实际两张工作台输出有各自的初始改色，因此这些比例只说明响应幅度的差别。白幕应变暖多少、皮肤与环境整体是否自然，仍需要独立的目标预期和真实评价。前轮灰阶失败与本轮的弱暖色保留并存，后续自动候选需要保留此正例，同时用真实换灯检查误传。[灰阶对照](2026-12-01-reference-neutral-chart-response.md)

另存未经调色的目标到窗框参考出片的亮度差，防止把两张输出之间的微小变化当作完整画面表现。四张输出的共同有效范围内，Gros 右白幕在窗框参考下相对原目标的亮度中位偏移为稳定版 −37.85、13 号 −73.07 RGB8。人像右脸颊为 −45.27 和 −30.20 RGB8。这些数值描述了两版的基础改色量，参考照片本身较暗，缺少目标作者给出的亮度预期。

另查了两种补样来源。Pixel Cube 的作者主页仍标记数据待发布，暂缺可核验的公开实拍配对。LightYourFace 的公开档含按参数渲染的补光分量，编辑验证档为约 700 MB。这类合成分量可用于受控补光，当前缺的是同一人物的实际换灯与使用许可明确的小样，本轮未下载这两套数据。[Pixel Cube 作者主页](https://yufanzhang82.github.io/) · [LightYourFace 数据说明](https://huggingface.co/datasets/GOBUNU/LightYourFace-160K) · [公开文件大小](https://huggingface.co/datasets/GOBUNU/LightYourFace-160K/tree/main)

## 复现

按数值回执中的地址下载三张发布 JPEG 到本机源目录，按角色保存为 `camera.jpg`、`window.jpg`、`wall.jpg`。两遍主运行耗时 100.48 和 175.08 秒，25 份文件逐件哈希相同，包括两版各六张 PNG 和四份同图，四份同图逐像素保持。另从原 JPEG 和落盘 PNG 重算增益拟合、共有区域、暖色方向和 RGB8 码值变化。既有工作台四项测试通过。照片和全部输出留本机。EGM 审查要求分开核证作者角色、色度方向、离线增益对照以及共有有效像素。当前仅为开发对照，使用同一权重及两个已用目标，没有修改软件或训练。[数值和哈希](2026-12-01-portrait-white-balance-choice-evidence.json)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$source = "$base/portrait-white-balance-choice-source"
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
$env:NO_PROXY = '127.0.0.1,localhost'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_portrait_white_balance_choice.py $base $source "$base/portrait-white-balance-choice-new-a"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_portrait_white_balance_choice.py $base $source "$base/portrait-white-balance-choice-new-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_portrait_white_balance_choice.py "$base/portrait-white-balance-choice-new-a" "$base/portrait-white-balance-choice-new-b" $base $source "$base/portrait-white-balance-choice-new-audit.json"
~~~

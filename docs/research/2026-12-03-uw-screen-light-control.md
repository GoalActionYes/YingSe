# 在连续实拍中找到与后期暖调接近的两侧脸颊变化

2026-12-03。华盛顿大学研究人员发布的两段视频中，实拍屏幕光在约 0.2 秒内改变了肤色。各取一对帧，两侧脸颊的变化都符合既有真实受光与数字暖调的匹配条件。用这些帧作普通参考，稳定 1.3 和 13 号均显著压暗了另一张目标人像，未通过画质门槛。两个片段属于同一发布来源，新增的是一个开发对照来源。[事前协议](../../experimental/adaptive-reference-20261113/uw-screen-light-control-protocol.md) · [作者发布页 C 节](https://grail.cs.washington.edu/projects/Light_Stage_on_Every_Desk/)

## 实拍和数字暖调怎样比较

以往分别拍摄的换灯照片经常有姿态或小范围位置差。本轮只读取发布画面左上标为 Input 的实拍部分。在同一镜头内按 3、6、9 帧间隔找脸颊肤色变化，并用左下的屏幕画面核对灯色方向。右侧算法结果未参与任何测量。将实拍变化与冻结的 OpenStill golden-hour 调色表比较。固定测量两侧脸颊，脸部、眼周和脸颊邻域均须通过原位配准。整个流程保留相机和网页视频已有的处理，曝光、白平衡的锁定情况未知。[作者视频与技术说明](https://arxiv.org/abs/2105.08051) · [调色表版本和许可](2026-11-30-openstill-look-supervision-intake.md)

| 片段 | 候选方向 | 同时满足色差和配准的方向 | 选中帧号，从 0 起 | 两侧脸颊方向余弦 | 调色／实拍幅度比 |
| --- | ---: | ---: | --- | --- | --- |
| 1 | 10,566 | 1 | 668 → 674 | 0.997／0.970 | 81.2%／87.2% |
| 2 | 5,004 | 3 | 667 → 673 | 0.988／0.995 | 95.2%／99.5% |

选中方向的两侧脸颊均为 100% 共同有效像素。第 2 段左脸颊的 RGB8 中位变化为实拍 (10, −1, −4)、后期 (9, 0, −5)，右脸颊分别为 (9, −1, −5) 和 (9, 0, −5)。两段选中帧的各区最大轴偏移分别为 0.453 和 0.503 工作像素。取片段 2 每 30 帧中的一帧，在原位和前后四帧范围内与片段 1 对比。两段的屏幕内容统计在零帧差时一致度最高，但实拍画面在所有范围的对齐试探中仍约差 18.2 RGB8。记录为同一发布来源下重用相近的屏幕内容，统计上不作为独立来源，原始拍摄和导出关系仍未知。[本机同镜头与数字四态](../../outputs/adaptive-reference-20261113/uw-screen-light-control-v1/zoom_video2/reference.png)

## 正常软件出片

两版使用同一张室内目标人像、80% 强度及默认手动微调。依次选用参考的基础实拍、同帧数字加暖、暖屏实拍、暖屏上再加同款数字调色。预期目标图和脸颊／白幕区域只用于评分。每版的同图导出逐像素保持。

以第 2 段基础实拍作参考，13 号在没有数字加暖时，对目标右脸颊和右侧白幕的误差已分别为 **48.96 和 78.49 RGB8**。给参考加上同款数字暖调，右脸颊只得到预期变化的 **37.8%**，右侧白幕为 **24.4%**。13 号等效减半后，两个区域的基础误差降至 24.43 和 39.11，暖调响应也分别降至 19.0% 和 11.6%。实际图中肤色发红，原本较亮的白幕明显压暗。稳定版 1.3 在这对输入中的基础误差比 13 号低，两项仍超线。两段的三种输出都未通过各区原状、开态误差、开关响应及跨灯差的联合门槛。[本机第 1 段成片](../../outputs/adaptive-reference-20261113/uw-screen-light-control-v1/zoom_video1/target-comparison.png) · [本机第 2 段成片](../../outputs/adaptive-reference-20261113/uw-screen-light-control-v1/zoom_video2/target-comparison.png)

本轮补上了普通单参考开发验证中一项缺口。静态照片很难配准时，同一机位、相邻帧确实能给出两侧脸颊同时匹配的对照。选中片段是受屏幕照射的暗室近景，拍摄参数和发布编码改变的贡献尚不清楚。单一来源不足以训练并验证新的自动策略。以后使用此类素材时，优先找独立人物、曝光和白平衡有记录的连续片段，与本组放在不同拍摄来源。软件候选要同时改善暗参考造成的底色跟随和有意变暖的增量。此轮无需训练，未进入产品修改和独立画质验收。

## 复查与复现

本机两次按相反片段及扫描顺序运行。两次分别解码 1,767 和 840 帧，选中的方向、指标和导出记录按字段一致。18 张正常工作台成片和其他诊断图共 31 张 PNG 逐文件哈希一致。素材、屏幕示意、脸部画面与完整成片保留本机。下载两段作者原视频至下列目录，文件名与哈希见脚本。使用已有的 OpenStill 色表和 Gros 开发目标。[验证脚本](../../experimental/adaptive-reference-20261113/probe_uw_screen_light_control.py) · [数值与文件身份](2026-12-03-uw-screen-light-control-evidence.json) · [既有调色表准备](2026-11-30-openstill-look-supervision-intake.md)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$script='experimental/adaptive-reference-20261113/probe_uw_screen_light_control.py'
& .tools/adaptive-env/Scripts/python.exe $script $base "$base/uw-screen-light-source-20261203" "$base/uw-screen-light-control-v1"
& .tools/adaptive-env/Scripts/python.exe $script $base "$base/uw-screen-light-source-20261203" "$base/uw-screen-light-control-v1-reverse" --reverse
~~~

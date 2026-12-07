# 五档实拍录像中的人脸偏色与暖调响应

从 Gros 公布的原录像恢复了同一人五档灯光各两帧。它们增加了映色的实拍压力对照。40 个灯档与固定调色配方的组合均未通过入库。课程版实际导出的 15 张照片中，原参考的灯光和明暗会明显影响目标肤色。同一份中档混光参考加暖后，目标左脸对预期暖调呈反向响应。 [公开采集说明](https://doi.org/10.3390/data4030130) · [事前协议](../../experimental/adaptive-reference-20261113/gros-video-light-intake-protocol.md)

## 受控资料与准入判定

第一包第 4 号有五份 Sony AX100 原始视频。发布者固定了相机、灯位和白色幕布，没有给出可核验的曝光及白平衡锁定状态。两次实际取帧分别为 0.367033 和 0.567233 秒，均为正面。各处测区在查看第一张原色帧后、运行比较前固定。持续不足一秒的同档帧用于检查短时漂移。五档与 Gros 既有照片归入同一来源，正式独立评估保持封存。 [发布档案与 CC BY 4.0 许可](https://data.mendeley.com/datasets/xgg8xcscr5/1) · [五档原始样帧](../../outputs/adaptive-reference-20261113/gros-video-light-native-verified-20261207/native-samples.png)

- 同档两帧的双向全图梯度相似度为 0.77–0.98。五档均有配准约束未通过，其中暖灯和高档的同档左脸颜色差为 4.04、4.28 RGB8。
- 十个无向换灯组合均未过既有几何门槛。冷灯与暖灯组合的双向梯度相似度为 0.626，最大轴位移为 3.71 个 960 × 540 分析像素。
- 五档左白幕都有一个通道达到 254 或 255。高档右脸也有 95.5% 的像素触及端点。现有拍摄即使在白幕位置稳定时也缺少足够的未剪切颜色来验证暖调幅度。40 个组合的 160 次区域检查均未联合通过区域统计或逐像素门槛。 [测区与取样限制](../../outputs/adaptive-reference-20261113/gros-video-light-compare-20261207/source-rois.png)

## 普通两图的实际出片

用已登记的另一张目标人像、当前课程版和固定 80% 强度。五张原始灯档参考各生成原样、固定加暖、固定加冷三份参考。模型只收到目标和当前参考。原样期待保持目标，固定编辑另以同一 LUT 作用于目标作为离线评分对照。手调保持默认，同图控制逐像素一致。

| 原始参考灯档 | 目标左／右脸相对原色的误差，RGB8 | 参考加暖后左／右脸风格响应 | 同时出现的左／右浅背景暖调响应 |
| --- | ---: | ---: | ---: |
| 冷灯 | 25.42／25.99 | 51.0%／81.8% | 120.8%／144.3% |
| 暖灯 | 16.57／15.77 | 28.6%／54.0% | 103.7%／139.2% |
| 低档混光 | 13.96／15.03 | 64.1%／82.2% | 115.0%／130.9% |
| 中档混光 | 25.54／24.79 | −7.2%／8.8% | 114.2%／135.2% |
| 高档混光 | 26.25／24.94 | 3.8%／27.4% | 129.5%／162.9% |

暖调响应用实际增量在期望 RGB 变化方向上的投影衡量。负值表示沿该方向发生反向变化。25.54 RGB8 表示对源参考关态的目标偏离，与风格幅度读数分开报告。冷调在这张目标的两个脸颊上低于有效风格信号线，表内脸颊比较仅用于暖调判断；冷调的绝对误差、浅背景及原始增量随回执保留。 [实际成片并排图](../../outputs/adaptive-reference-20261113/gros-video-light-compare-20261207/comparison.png) · [逐区回执](2026-12-07-gros-video-light-evidence.json)

本轮明确了新样片里两类问题同时存在。脸部和浅背景的响应差异支持分区检查，尚不能由这些样片归因到仅换灯。继续使用这些录像做开发压力回归。补足训练数据优先核查相机锁定、同灯复拍和白幕剪切三项。

## 本机复验

两个公开 ZIP 共 55 段录像，单段约 200 MiB。实际只取第 4 号五段在归档内的压缩前缀和尾部。各条目按发布版本的长度与 ETag 核验 HTTP 206 范围。MP4 索引位于片尾，从压缩块重启取到原视频参数，要求两个不同的缺省压缩字典对整段 MP4 尾部得到相同字节。完整压缩流 CRC 未读到，所有范围与本机原片身份均单独记录。没有按整段视频或音频交付。五档固定样本的成功下载运行共收到 69,732,998 字节，复用了试取的暖档前缀；归档目录、试取和成功运行合计少于 96 MiB。

本地重新解出五段前缀和十张 PNG，使用取样环境时逐字节相同。带研究附加包的另一份 Pillow 环境曾使暖灯第一张 PNG 压缩字节变化，解码后 960 × 540 像素完全相同。从正反顺序分别执行映色对照，35 份输入、成片及回执逐字节一致。正序 26.0 秒，含固定样张读取、配准、应用分析及 PNG 导出。另从实际 PNG 独立复核 60 项区域误差或编辑增量。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
$course = 'C:/Users/HP/.codex/worktrees/course-linear-aligned-fallback/创新联合大作业'
$env:PYTHONPATH = ".;$r"
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& $py -X utf8 "$r/probe_gros_video_light_intake.py" replay "$b/gros-video-light-native-verified-20261207" "$b/gros-video-light-replay-$stamp"
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
& $py -X utf8 "$r/probe_gros_video_light_compare.py" "$b/gros-video-light-native-verified-20261207" $course "$b/gros-video-light-recheck-$stamp" --reverse
~~~

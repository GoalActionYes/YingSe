# 两组真实手机小幅曝光对照

DAST 的实际欠曝与当前轻度数字暗化相距较大。为建立新的开发对照，按编号取德州大学达拉斯分校作者公开档案的前两组，实际画面分别为会议室和带台灯的办公桌。论文记录了固定 ISO、固定镜头位置、启用自动白平衡，并以约三分之一档采集 10 个室内外场景。数据在本机用于课程研究。 [原论文采集说明](https://arxiv.org/pdf/2004.10365#page=4) · [作者档案](https://personal.utdallas.edu/~kehtar/ImageEnhancement/HDR/Scenes/) · [先前 DAST 核验](2026-12-02-reference-highlight-plateau-exposure.md)

每组先验证 ZIP 目录及 ETag，再按固定顺序读取 8 张原相机 JPEG。两包合计成功分段响应体 5,089,301 字节。首个符合对齐、共同像素和亮度条件的是 `f (15)` 与 `f (16)`。两组文件级快门为 1/48 秒和 1/60 秒，物理变化 0.322 EV，各组光圈和 ISO 不变。发布表对 `f (15)` 写 1/50 秒，本次以 EXIF 为准。照片由同型号 Nexus 5 拍摄，自动白平衡模式保留。 [取样协议](../../experimental/adaptive-reference-20261113/phone-exposure-bracket-intake-protocol.md)

最长边 640 像素的预览上，会议室共同有效区的绿色中位值为 122、103、103，办公桌为 119、100、100，依次对应相机基准、相机暗帧和数字暗帧。两组数字自然对数增益均约 −0.36，靠近预设范围下界。匹配中央绿色中位数后，数字和实拍仍存在 3.77 与 6.61 RGB8 的 RGB 平均绝对差。灯和浅色表面的局部亮度可见不同。相机曝光、相机处理和自动白平衡均可能影响对照。这两组用于开发诊断，范围为同一手机和两组无人场景。 [会议室本机三联图](../../outputs/adaptive-reference-20261113/phone-exposure-bracket-a/Scene-01/comparison.png) · [办公桌本机三联图](../../outputs/adaptive-reference-20261113/phone-exposure-bracket-a/Scene-02/comparison.png) · [分段、帧与数值回执](2026-12-02-phone-exposure-bracket-intake-evidence.json)

首次取件因单帧 Pillow JPEG 对象不提供 `n_frames` 而停在部分产物。按单帧格式检查恢复后，正式取件约 27.67 秒，两遍比较约 2.97、2.69 秒。独立读取校验 16 张原文件的 CRC 和 SHA-256，复算数字匹配，9 个成片或数值文件逐字节一致。媒体留在本机。复现可使用已有本机档案，或按作者归档重新取件。

~~~powershell
$env:PYTHONPATH = 'experimental/adaptive-reference-20261113'
$env:OPENBLAS_NUM_THREADS = '2'
$base = 'outputs/adaptive-reference-20261113'
$source = "$base/phone-exposure-bracket-source-replay"
$a = "$base/phone-exposure-bracket-replay-a"
$b = "$base/phone-exposure-bracket-replay-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_phone_exposure_bracket_intake.py fetch $source
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_phone_exposure_bracket_intake.py compare $source $a
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_phone_exposure_bracket_intake.py compare $source $b
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_phone_exposure_bracket_intake.py $source $a $b
~~~

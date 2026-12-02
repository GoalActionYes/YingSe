# 同次曝光的人像对照显示风格迁移幅度随场景变化

把三份不同相机的人像曝光分别显影为 Portra 400 和 Ektar 100，再用真实成片检查映色。旧方法拿到参考的前后版本后，三个方向的整图、脸部和浅色区误差均低于 13 号原强度。参考图拟合良好，目标上仍有两组风格偏弱，一组浅色区变化过大。完整通过 **0／3**，保留成片并结束这项固定三次映射的晋级。本轮使用额外参考版本作开发验证，普通自动两图软件和课程交付版没有因此换版。 [事前协议](../../experimental/adaptive-reference-20261113/negs-same-exposure-protocol.md) · [本机成片](../../outputs/adaptive-reference-20261113/negs-same-exposure-verified-a/comparison.png)

## 素材和实际比较

从 Negs 发布目录取三份来自 Signature Edits 的实拍线性 DNG 副本，共 1,488,408 字节。三张分别来自 Nikon D800、Canon EOS 6D 和 EOS 2000D。登记尺寸、来源和 SHA-256 与下载匹配。三位人物及原始画面均不同，三张共享同一素材发布平台，两位摄影者未具名。此次开发测量的浅色区是自动取得的低饱和亮部。其中红背景人像仅 491 像素符合区域条件。画面没有专门设置的白墙标板。可识别人物照片和全部成片仅留本机。 [输入来源及许可](https://getnegs.com/try/sample/README.md#provenance-and-rights) · [原始来源条款](https://www.signatureedits.com/free-raw-license-terms/)

用外部 Negs 生成同一份曝光的两种成片，固定 Portra Endura 相纸、白平衡和手动曝光滑杆 0 EV。RAW 默认开启「匹配相机亮度」，实际曝光会随胶片重算。该条件在后续从回执和原工具实现得到确认。 [对比固定曝光](2026-12-03-negs-recipe-support.md)关闭颗粒、光晕、两种扩散、DIR Couplers 和 Glare。原尺寸 JPEG 均有 ICC，转 sRGB 后长边 768 像素，三组梯度相似度最低 0.9986。普通双图臂走 1.3 与第 10 阶段 13 号的导入、分析及 PNG 下载，强度 80%。减半臂从 13 号成片按编码 RGB 再与目标原图等权混合。离线三次映射只从该方向的参考前后图与目标基准图出片。目标的 Ektar 成片在这个方向只用于评分，以相同 80% 合成为预期。三张图按事前固定顺序分别充当一次参考和一次目标。 [外部工具及授权说明](https://getnegs.com/try/credits) · [数值摘要](2026-12-03-negs-same-exposure-evidence.json)

| 目标及参考 | 整图误差，13 号／减半／离线 | 脸部误差，13 号 → 离线 | 浅色区误差，13 号 → 离线 | 离线风格幅度，整图／脸部／浅色区 |
| --- | ---: | ---: | ---: | ---: |
| 红背景人像，眼镜人像作参考 | 7.96／3.89／1.00 | 6.69 → 1.11 | 8.74 → 1.10 | 61%／57%／59% |
| 牛仔服人像，红背景人像作参考 | 11.53／6.04／1.28 | 16.98 → 1.93 | 17.05 → 2.14 | 48%／50%／49% |
| 眼镜人像，牛仔服人像作参考 | 8.54／4.40／2.43 | 9.10 → 2.91 | 6.73 → 3.59 | 129%／140%／278% |

误差为 RGB8 MAE。响应幅度为实际变化在预期变化方向上的投影，门槛 75%–125%。参考留出格的误差为 0.63–0.72 RGB8，只衡量对本参考图的重建。眼镜人像的浅色区还略差于减半臂的 3.57 RGB8。按已出片的线性响应，在量化和裁切前，第三组整图投影至少需要把当前变化乘以 0.58，浅色区至多允许乘以 0.45。这两项约束没有交集，给当前输出统一调力度不足以解决这组的区域失衡。这个计算只描述该方向的变化，不作为调整后的画质成绩。

从新素材得到的下一项研发判断是，同一风格应如何作用于目前参考较少覆盖的目标颜色，仍值得用确切配方做比较。坏成片既有迁移不足也有浅色区过量，两者发生在不同参考和目标上。参考来自同一次曝光的事实已得到控制，仍不能把错误归于单一的三次模型阶数或断定所有颜色表都无效。现有资料是固定外部胶片风格的开发控制，仍缺真实作者同款目标、白墙负例验证、独立自然评价和视频验收。

## 复核和复现

沿同一浏览器会话连续切换时，眼镜照的 Ektar 图在反序复跑中差 0.87 RGB8。改为每次打开照片都用新的编辑会话，按胶片切换后重置调整，再关闭六项效果。两遍反转样片和风格顺序，共约 72 秒，六份外部成片逐一同哈希。每次记录的 125 个控件状态里，同一风格两遍一致。两种风格间仅三个已关闭颗粒模块的参数值不同。色彩转换的初试 PNG 还因动态 ICC 创建时间而各自异哈希。确认原六份像素逐个相同后，将已经转完的 sRGB 像素规范写入本机输入 PNG。EGM 评审要求的目标侧评分隔离已落实，普通出片和离线成片回执均先写入，再进行目标侧评分。

最终两遍 PNG 与数值报告共 36 份逐件同哈希。区域蒙版逐像素一致。独立从成片重算 54 个区域的绝对误差和可测投影，两个版本的三张同图对照均逐像素保持。已有工作台 4 项回归通过。最终结果 SHA-256 为 `43bb7a1d28ce3107be091e892b222ae023f02e8d829afbfdbffa487793e9fee2`。本轮无训练与付费支出。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$source = "$base/negs-same-exposure-source"
$renders = "$base/negs-same-exposure-render-check"
$script = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$script;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:NO_PROXY = '127.0.0.1,localhost'
$edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
node "$script/export_negs_same_exposure.cjs" $source $renders "$source/playwright-runtime/package/index.js" $edge
& ./.tools/adaptive-env/Scripts/python.exe "$script/probe_negs_same_exposure.py" $renders "$base/negs-same-exposure-check-a"
& ./.tools/adaptive-env/Scripts/python.exe "$script/probe_negs_same_exposure.py" $renders "$base/negs-same-exposure-check-b"
~~~

源目录按发布目录保留三个 DNG 和 `catalog.json`。Playwright Core 1.58.2 只解压在研究目录，Edge 使用 158.0.4370.45。线上显影工具的 WASM 版本以回执里的 ETag 记录，若网站更新，需核对实际输出哈希。照片、浏览器环境与全尺寸成片保留本机。

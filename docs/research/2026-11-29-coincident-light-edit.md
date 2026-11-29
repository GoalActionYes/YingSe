# 实拍灯斑与后期暖色落在同一处时，13 号仍明显响应换灯

把真实换灯产生的暖色，与在相同位置制作的受控后期暖色分别输入现有 13 号工作台。四组参考的暖斑位置、方向和中位色度幅度均匹配。观察到的主要问题是：原参考未经进一步换灯或局部编辑时，已经让 88 个登记测区的成片偏离目标原图超过原定上限。真实换灯又使 83 个测区相对这份基准成片变化超过 3 RGB8，而匹配的局部暖色在任何登记测区都没有引起这么大的变化。[参考灯斑位置](../../outputs/adaptive-reference-20261113/coincident-light-edit-a/same-spot-locations.png) · [杯子参考到人物白幕](../../outputs/adaptive-reference-20261113/coincident-light-edit-a/fau/bmug_w_b-w_r/gros-3/comparison.png)

## 对照如何构造

四组分别取 MIT 复印室、Beyond RGB、FAU 狮子和 FAU 杯子的两档实际换灯照。基准与实拍换灯直接保存原图像素。第三张用同一灯斑掩膜制作实验暖色，只把实际色度中位差叠到基准图的 a*、b*，保留原 L*，在边缘羽化。然后从实际保存的图复核位置、面积和色度；保持四组固定素材，未补选图片。输出给工作台时各组只有一个普通参考和一个目标，不接收配对图、灯档、测区或目标答案。RSR 作者的两个发布入口均转到机构登录，本轮沿用实际可读的四组资料。FAU 是固定布景的公开预览，曝光和白平衡缺少逐档记录，保留为整套实拍换灯条件。[事前协议](../../experimental/adaptive-reference-20261113/coincident-light-edit-protocol.md) · [RSR 作者资料](https://color-cvc.github.io/relighting_from_image/) · [RSR GitHub 发布入口](https://github.com/CVC-Color/DeepIntrinsicRelighting#rsr-real-scene-relighting-dataset)

| 参考与实际灯斑 | 暖斑交并比 | 局部编辑色度幅度／实拍 | 换灯导致的最大成片变化，RGB8 | 局部编辑导致的最大成片变化，RGB8 |
| --- | ---: | ---: | ---: | ---: |
| MIT 复印室金属球附近 | 0.656 | 0.950 | 7.18 | 0.18 |
| Beyond RGB 布料与台面交界 | 0.889 | 0.983 | 7.53 | 0.03 |
| FAU 狮子眼口一侧 | 0.953 | 0.984 | 10.24 | 0.74 |
| FAU 杯口 | 0.948 | 0.977 | 10.65 | 2.32 |

灯斑内的实拍与后期色度差方向余弦都超过 0.9995。共同有效覆盖为 85%–100%。亮度和其他区域仍明显不同，真实换灯在共同有效灯斑里的 L* 中位变化为 3.60–18.94，受控编辑为 −0.04 至 0.11。真实换灯和实验编辑在灯斑内的色度向量差的中位长度为 0.62–2.27 Lab，在灯斑外为 2.23–7.78 Lab。原尺寸编辑在 MIT 灯斑的羽化范围内有 737／4,874 个像素进入色域限制，其余三例各不超过 7 个。两路参考的共同点限于已测暖斑，不能据成片差别单独归因于亮度。[完整工作台分区、匹配数值和裁切复核](2026-11-29-coincident-light-edit-evidence.json)

## 成片与 EGM 复核

13 号以 80% 强度对 2 张浅墙、3 位人像导出 20 组原尺寸 PNG。每组为参考基准、实际换灯、后期暖色和同图检查。同图 20／20 逐像素保持。12 个跨类人像组合的 60 个测区均出现原色偏移。杯子参考到第 3 位人像时，最重的右侧白幕在基准参考下已偏离 96.43 RGB8，换灯后为 86.98 RGB8，后期暖色相对基准成片只变化 0.94 RGB8。换灯有时增加偏色，有时减轻已有偏色。应同时看相对目标原图误差和替换参考造成的变化。[人物实际输出](../../outputs/adaptive-reference-20261113/coincident-light-edit-a/fau/bmug_w_b-w_r/gros-3/comparison.png) · [浅墙实际输出](../../outputs/adaptive-reference-20261113/coincident-light-edit-a/wall/mit/wildrelight-wall/comparison.png)

EGM 要求先核对参考的实际对象与目标是否对应。定位图确认两幅名为暖墙来源的参考中，受控暖色也没有落在原登记墙面上。四组均作为跨类保护及现场灯色误传对照。保留原暖墙开态评分供比较，但 0／20 的旧联合结果无法证明这些新参考漏迁移了该有的墙面暖色。只有杯子在 11／22 个测区引起同方向的非微小输出变化，另三组均为 0／22。这个指标还需与幅度和实际目标误差一起解读。真实换灯与局部颜色的作用范围和强度不同，13 号结果证明两种参考产生了不同响应，仍未说明它依据哪条线索区分。[原暖墙正例与门槛](2026-11-24-matched-wall-warmth-workbench.md)

这组失败图登记为新增开发回归。下一步把现场换灯的变化分成灯斑内与周边，并保持同一对象和参考内容，先检查哪一区域在推动大范围偏色。同时沿用已登记暖墙、暖肤和 Film B 正例，验证保色时有意风格是否仍能传递。固定局部亮度线性法已有失败记录。本轮未安排训练，也没有形成独立候选或进入正式真人和视频验收。[既有局部亮度反例](2026-11-25-single-reference-luma-coupling.md)

## 复现

从项目根复用本机数据和现有运行环境，用尚未存在的输出目录。两次完整运行约 110 秒和 83 秒。120 张 PNG 和 3 份 JSON 逐字节相同，服务器临时状态及另做的定位板不计入。第二次在第一次读取目标开态前校验 80 张已导出 PNG 和回执，另记录 20 次测区计算和 8 次开态读取。从落盘 PNG 独立核对 88 个测区的误差、20 次同图、参考羽化区保持和色域结果。原始输出结果 SHA-256 为 `e29c4881abbf5feb50c4f4cd27eb4996a01a33449b160eb16468247b28fe9a58`。照片和运行环境留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl"
$env:OPENBLAS_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_coincident_light_edit.py $base "$base/coincident-light-edit-new"
~~~

# 真人混合光局部去紫显影核对

在一张包含两张脸、浅色墙和椅子的混光照片上，成功重放了编辑者单独添加的局部去紫。作者蒙版同时覆盖部分脸、手臂和一处墙面，对另一处墙和椅面几乎不起作用。蒙版内的去亮度色度变化中位数为 2.15 RGB8，低于 3 的事前准入线。保留为弱编辑的素材线索，独立验收清单仍是 37 对、30 个保守内容组，正式结果仍为 0 组。 [事前协议](../../experimental/adaptive-reference-20261113/pixls-mixed-light-mask-admission-protocol.md) · [现有封存素材](2026-12-05-documented-darken-intake.md)

## 对齐与单项开关

最初取得编辑者 2019 年同一照片的两张相邻操作截图。它们的选框和应用界面不同，不能直接作为干净的整帧色差对照。后来找到编辑者 2020 年对同一原片发布的另一套处理。原片由 Alessandro Amato del Monte 以 CC BY-NC 4.0 发布，编辑者 Boris Hajdukovic 在教程中分别描述了中和室内黄光和用额外蒙版处理紫光。XMP 有两个启用的通道混合器。固定 darktable 5.6.2，仅把后一个实例的启用位从 1 改为 0，两份配置只差一字节。打开时多出一个名为 `channel mixer • 1` 的 TIFF 蒙版页，其他两张蒙版逐像素相同。实际两态均为 1024 × 681 的 sRGB 图像。 [原片与许可](https://discuss.pixls.us/t/how-to-process-mixed-conditions-lightning-getting-nice-colors-in-darktable/13800/1) · [单独蒙版的说明与 XMP](https://discuss.pixls.us/t/new-channel-mixer-thread-how-do-you-channel-mix/17256?page=3)

| 原生蒙版区 | 像素数 | 色度差中位数 | 色度差 P95 |
| --- | ---: | ---: | ---: |
| 权重至少 80% | 54,824 | 2.15 | 4.50 |
| 权重为 0 | 195,100 | 0.00 | 0.00 |

单位为 RGB8。通道差去除亮度后，再平均红蓝分量的绝对变化。高权重区有一部分明显变化，但整区中位数未过线，本次不纳入正式素材。看图后在对应的固定区域复核蒙版，成人脸颊中位权重为 94.9%，手臂为 72.2%，右侧一块墙为 49.0%，中部墙为 0%。这几处是便于理解蒙版的示例，未用于改动准入线。即使能把人物分割得很准，仍要识别哪些人物和环境表面受到同一道颜色影响。 [关闭局部处理](../../outputs/adaptive-reference-20261113/pixls-mixed-light-admission-20261207-a/off.png) · [开启局部处理](../../outputs/adaptive-reference-20261113/pixls-mixed-light-admission-20261207-a/on.png) · [编辑者蒙版](../../outputs/adaptive-reference-20261113/pixls-mixed-light-admission-20261207-a/author-mask.png)

## 复验

原始 RAF 为 26,683,696 字节，侧车为 11,969 字节。两份附件均按文件校验身份。截图、原片、侧车、完整成片和运行时留本机，用于非商业研究。正序和反序的三份 PNG 哈希、完整数值回执逐字节一致。另从落盘 PNG 独立复算测区像素数、色度中位数和 P95。本轮只验证了对一幅照片单独开关作者操作的结果。没有打开正式封存素材、运行映色、训练模型或邀请评价。 [数值与哈希](2026-12-07-pixls-mixed-light-mask-admission-evidence.json) · [现有 darktable 5.6.2 环境](2026-12-04-darktable-author-version-replay.md)

原件从 [论坛 RAF 附件](https://discuss.pixls.us/uploads/short-url/5SheQ4wDhKypZcRnJ1aW5nEg9z.raf) 和 [编辑者 XMP 附件](https://discuss.pixls.us/uploads/short-url/fzYSScvevDrGwbXhQdOfiCym1zv.xmp) 取得，XMP 本机名为 `boris-2020.xmp`。从研究工作树将根目录映射到空闲 ASCII 盘符，以免 Windows 原生工具路径解析的差异影响显影。下面以 `Q:` 已映射为项目根为例，输出使用新路径。

~~~powershell
$base = 'Q:/outputs/adaptive-reference-20261113'
$src = "$base/pixls-mixed-light-local-edit-intake-20261207"
$cli = "$base/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
$driver = 'Q:/experimental/adaptive-reference-20261113/probe_pixls_mixed_light_mask_admission.py'
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& 'Q:/.tools/adaptive-env/Scripts/python.exe' -X utf8 $driver "$src/20180922_FUJ8679.raf" "$src/boris-2020.xmp" $cli "$base/pixls-mixed-light-mask-admission-repro" --reverse
~~~

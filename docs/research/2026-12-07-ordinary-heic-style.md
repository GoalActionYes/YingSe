# iPhone 普通 HEIC 的拍摄风格数据实测

一份公开的 iPhone 16 Pro Max 普通 HEIC 同时带有风格参数、线性缩略图和风格变化图。缩略图与主图通过同坐标检查，说明这一份参考文件可以携带同画面、随位置变化的信息。缩略图的显示颜色和苹果「标准」成片仍未核验，现阶段保留实际文件证据。 [输入、解码及参数回执](2026-12-07-ordinary-heic-style-evidence.json)

续测从主图 EXIF 确认当前成片的拍摄风格标记为「标准」。将缩略图当作编辑前图在两张目标上引入明显误调，尚未取得同一原件的另一个可比较原生风格状态。 [标准态负例](2026-12-07-heic-standard-negative.md)

## 三份实拍样例

| 机型 | 主图显示尺寸 | 与主图相连的风格信息 |
| --- | --- | --- |
| iPhone 15 | 3024 × 4032 | 三项均缺失，保留 HDR 增益图 |
| iPhone 16e | 3024 × 4032 | 三项均缺失，保留 HDR 增益图 |
| iPhone 16 Pro Max | 4284 × 5712 | 三项齐备，另有 HDR 增益及皮肤等辅助图 |

先核对 Photoview 的两份公开测试原件，发现机型分别为 iPhone 15 与 16e，保留为对照。随后按同一准入补入 PiGallery2 作者公开提供的 16 Pro Max 实拍 HEIC，原件 3,946,347 字节。上一轮的 iPhone 16 Pro 空间 HEIC 也没有三项风格信息，可见即使机型接近，实际文件的内容仍要逐份核对。 [事前协议](../../experimental/adaptive-reference-20261113/ordinary-heic-style-intake-protocol.md) · [Photoview 原件来源](https://github.com/photoview/photoview/issues/1205) · [PiGallery2 原件来源](https://github.com/bpatrik/pigallery2/issues/965) · [空间照片复验](2026-12-07-reference-heic-style-intake.md)

## 确认了哪些信息

- 主图的风格记录可按文件位置读为二进制属性表，版本为 14，共 57,534 字节。内部含 51,840 字节系数、516 字节曲线和两份各 2,048 字节数据。字段规模和独立格式观察一致，尚未验证苹果使用这些参数的完整渲染过程。 [独立格式记录](https://github.com/nathanatgit/Shalielie/blob/d8bb7ad593fcab0f6a98c2e13a131477d1b6598b/facts.md#41-the-styles-plist-field-by-field)
- 线性缩略图实际解码为 768 × 1024。按显示方向对齐缩至长边 256，主图与缩略图梯度相似度为 0.9715，位移小于 0.02 像素，通过原几何标准。缩略图和主图的匹配只验证了构图对应。该辅助项目未附独立颜色属性，解码 PNG 没有 ICC，无法直接以同一显示色彩解释两份结果。
- 风格变化图解码为 3072 × 4096，带 Display P3 Linear 配置。相机容器声明缩略图与变化图为每通道 10 位，解码均保存为 16 位 PNG。变化图的通道读数集中在中点附近；其像素以变化量的身份保存，不作为可见参考成片。 [独立格式记录](https://github.com/nathanatgit/Shalielie/blob/d8bb7ad593fcab0f6a98c2e13a131477d1b6598b/facts.md#42-delta-map-neutral-never-the-donors)

苹果照片应用可以调整支持照片的拍摄风格。这个原件还缺少同一文件经苹果原生输出的「标准」态和风格态，因此不能把主图与缩略图的颜色差当作用户施加的调色。待取得可复验的两份 Apple 原生状态，再用它们检验该线索能否减少映色的跨场景误染。当前只核实了文件所含信息，课程版和剪映实拍对照结论仍以已有成片为准。 [Apple 拍摄风格操作说明](https://support.apple.com/en-gb/guide/iphone/iph629d2cd37/26/ios/26) · [剪映与映色实际对照](2026-12-07-current-course-vs-jianying.md)

## 本机复验

实际使用 libheif 1.23.2。正、反序用时 6.27 和 6.22 秒，11 个 PNG 与两份回执逐字节一致。另按属性表内容从原件独立定位原始负载，并核对两份 16 位辅助图的 18 个通道分位数。几何比较未使用目标颜色真值。照片、元数据原件和 PNG 只留本机，提交保留复现代码、数值及哈希。

首两份测试原件路径为 `api/scanner/test_media/real_media/heic.heic`、`api/scanner/test_media/real_media/user.heic`，固定提交分别为 `32ff4e8174e0b8855aa9af62dca1554250989c9f` 和 `57aecae9d3190d8ea5a094cedb5cef75254cbf4a`。第三份只从公开 ZIP 读取 `IMG_0307.HEIC`，ZIP 的 SHA-256 为 `cfcf1b8441c9d8a6518747335308ff47f0384c918e684fc8bddc75d7a9511f9e`。 [第一份提交](https://github.com/googollee/photoview/commit/32ff4e8174e0b8855aa9af62dca1554250989c9f) · [第二份提交](https://github.com/googollee/photoview/commit/57aecae9d3190d8ea5a094cedb5cef75254cbf4a) · [第三份发布](https://github.com/bpatrik/pigallery2/issues/965)

沿用[空间原件的研究环境](2026-12-07-reference-heic-style-intake.md#复验)，三份文件放入同一输入目录，输出使用新目录。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$source = "$b/ordinary-heic-style-20261207-source"
$decoder = (Get-Command heif-convert).Source
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_ordinary_heic_style_intake.py" $source $decoder "$b/ordinary-heic-repro-$stamp-a"
& $py -X utf8 "$r/probe_ordinary_heic_style_intake.py" $source $decoder "$b/ordinary-heic-repro-$stamp-b" --reverse
~~~

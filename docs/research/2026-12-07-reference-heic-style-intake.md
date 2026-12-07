# iPhone 空间 HEIC 的附加图未提供编辑前颜色

在一份拍摄者公开发布用于格式测试的 iPhone 16 Pro 原始 HEIC 里，实际解出了主图、HDR 增益图、深度图和立体照片的两张视图。容器中没有与主图关联的拍摄风格记录、线性缩略图或风格变化图。两张附加的 RGB 图确认为不同视角。这份原件不能用于恢复编辑前后调色。 [事前协议](../../experimental/adaptive-reference-20261113/reference-heic-style-intake-protocol.md) · [公开格式测试](https://github.com/exiftool/exiftool/discussions/480)

## 原件和像素

文件包含 123 个图像容器项目，项目数包含编码图块和元数据。主图为 5712 × 4284。HDR 增益图为 2856 × 2142，深度图为 768 × 576。两张 2688 × 2016 的图在同一 `ster` 组，项目 ID 为 122 和 95。以本机 libheif 解码后，按各自 ICC 转至 sRGB，长边同缩至 256。两张视图的梯度相似度为 0.587，低于既有同坐标核验的 0.90。未配准平均色差为 26.49 RGB8，这个读数包含视角和像素位移。 [既有同坐标核验方法](../../experimental/adaptive-reference-20261113/probe_portrait_published_edits.py) · [原件、关系及像素哈希](2026-12-07-reference-heic-style-intake-evidence.json)

额外核对两份之前已经核验的 HDR／SDR JPEG 对照。它们均未出现这三类拍摄风格标识。增益和深度图能提供显示或几何信息，这两个对照与空间原件均未给出在相同显影下的标准态与风格态。Apple 说明支持的照片仍可更改拍摄风格，第三方也记录了这些结构在部分原生照片里的存在。本次只排除了这份真实空间原件的用途。 [Apple 拍摄风格说明](https://support.apple.com/en-lamr/guide/iphone/iph629d2cd37/ios) · [第三方容器观察](https://github.com/nathanatgit/Shalielie/blob/d8bb7ad593fcab0f6a98c2e13a131477d1b6598b/facts.md)

## 对普通两图路线的影响

把多图 HEIC 的另一张 RGB 图当成作者编辑前参考，会把视差和内容错位误当成颜色编辑。先核对项目与主图的实际关系，再接受有来源的同曝光标准态和风格态。当前样例无可信编辑对照，未进入实际调色重放，没有候选画质结论。拍摄风格所需的两个原生状态仍未取得。普通参考图的灯色与风格识别继续由原有开发门槛和独立评估验证。

## 复验

只读取得发布 ZIP，共 17,132,563 字节。从中按原名读取一份 8,911,858 字节的 HEIC，同包视频未解包。原文件、完整 PNG 和 ZIP 留本机。实际使用本机 libheif 1.23.2。同一来源两次验证用时 9.45、9.47 秒，五份 PNG 和 JSON 回执逐字节一致。另从原文件重读立体组的项目 ID，核对尺寸并从落盘帧复算 RGB8 平均色差。最初两个复验进程缺少几何检验依赖，在运行前退出。切换为项目既有研究环境后完成两遍。

运行于研究工作树，沿用[既有实拍样张研究环境](2026-12-07-gros-video-light.md#本机复验)。把原件放在下列本机路径，使用新输出目录。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$decoder = (Get-Command heif-convert).Source
$source = "$b/reference-heic-style-20261207-source/IMG_8619.HEIC"
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_reference_heic_style_items.py" $source $decoder "$b/reference-heic-repro-$stamp"
~~~

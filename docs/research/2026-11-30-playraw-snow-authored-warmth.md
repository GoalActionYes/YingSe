# 作者雪景调色的发布对照及跨场景基线

同一原片的两份作者公开编辑都可追溯。Windows darktable 在原样作者侧车导出时退出，单操作开关未取得成片。两张实际发布 JPEG 已通过 1.3 和 13 号的普通入口，得到墙面和人像的原尺寸成片。13 号能响应参考变化，同时在目标白幕和白墙产生较大变化。这一阶段增加了一组实际作者参考的开发回归，尚无画质候选。[单操作预检](../../experimental/adaptive-reference-20261113/playraw-snow-authored-warmth-protocol.md) · [发布成片对照协议](../../experimental/adaptive-reference-20261113/playraw-snow-authored-endpoints-protocol.md) · [数值及档案身份](2026-11-30-playraw-snow-authored-warmth-evidence.json)

## 作者原件与单操作重放

摄影者 alpinist 发布了一份 Olympus E-M10 雪景 ORF。Donatzsky 在同一原片上发布技术白平衡与 RGB 色彩平衡调色版，并说明试图在各版本间维持前景雪的色度。两张 JPEG 均为 1440×1080。逐张核对内嵌 XMP 和各自侧车，有效实例、蒙版历史及模块顺序一致。两版共用 AgX、色彩校准和原色彩平衡参数。调色版另有活动的 Color Balance RGB 实例、配置降噪和 diffuse。作者两个实际发布版本的区别包含这三项。[摄影者和调色者原帖](https://discuss.pixls.us/t/editing-shots-illuminanted-by-strongly-colored-light/54269) · [调色者的对照说明](https://discuss.pixls.us/t/editing-shots-illuminanted-by-strongly-colored-light/54269/9)

两份 JPEG 和侧车共 699,152 字节。原片 14,251,684 字节，分别从两个公开对象入口续传，最终 SHA-1 和下载对象名一致，另记录完整文件 SHA-256。首楼原照片单独标注 CC BY-SA 4.0，调色者未为 JPEG 和侧车另行标注，以论坛条款所列 CC BY-NC-SA 4.0 将它们及派生成片限定在本机非商业核验。软件和随包素材不包含这些文件，Git 阶段提交只含源码、报告及小型数值。[论坛第 3 条](https://discuss.pixls.us/tos#user-content-license)

复用既有 Windows darktable 5.4.1，在隔离配置、两线程 CPU 与 ASCII 路径下，优先用原封未改的作者调色侧车处理已核对的 ORF。进程以 `0xC0000005` 退出，日志见导入 XMP 后的访问异常，未产生 TIFF。关闭态侧车已在内存独立核对，零起始偏移 13,846 的启用位是唯一变化，尚未进入渲染。前一次同一 Windows 发行版本已在别的作者侧车上出现相同异常，因此这次停止于首个真实失败。现有日志未定位具体模块或根因。EGM 范围复核的原件身份、因果单开关、色彩比较与授权边界均记录于协议与数值摘要。[既往 Windows 导出验证](2026-11-19-playraw-sky-toggle.md) · [darktable 命令行说明](https://docs.darktable.org/usermanual/development/en/special-topics/program-invocation/darktable-cli/)

## 两张发布照实际引起的变化

两张 JPEG 转至 sRGB 后，整图相差 17.02 RGB8，红减蓝变化中位数为 +40。登记前景雪相差 12.24，红减蓝为 +30。结果对应全部作者发布编辑。单独新增 RGB 色彩平衡对雪的影响仍待可用渲染环境。

| 目标区域与软件 | 技术白平衡参考下偏离目标原图 | 作者调色参考下偏离目标原图 | 两份成片之间的色差 | 两份成片间红减蓝中位变化 |
| --- | ---: | ---: | ---: | ---: |
| MIT 左墙，1.3 | 10.50 | 6.57 | 5.67 | +14 |
| MIT 左墙，13 号 | 15.92 | 9.84 | 8.69 | +22 |
| Gros 右白幕，1.3 | 32.54 | 32.62 | 12.62 | +32 |
| Gros 右白幕，13 号 | 36.70 | 35.78 | 9.53 | +26 |
| Gros 右脸颊，1.3 | 35.67 | 35.43 | 6.01 | +17 |
| Gros 右脸颊，13 号 | 12.16 | 8.40 | 5.51 | +14 |

数值单位为 RGB8 码值。13 号在这个人像上减轻两颊偏离，同时右白幕仍偏离原图约 36 RGB8，换用调色版参考时右白幕测区每个像素的三通道平均绝对差均超过 3。两版的两次导出仅使用目标原图及一张作者成片，每次相同目标和 80% 强度。四个同图导出逐像素保持。没有这两个目标对应的作者调色答案，表中偏离原图用于记录发生的变化，不能代替风格质量评分。这组导出可用于以后回看模型在真实作者参考下是否仍出现白幕变化与肤色变化幅度不协调的现象。[MIT 成片对照](../../outputs/adaptive-reference-20261113/playraw-snow-authored-endpoints-a/mit-comparison.png) · [Gros 成片对照](../../outputs/adaptive-reference-20261113/playraw-snow-authored-endpoints-a/gros-comparison.png)

## 复现与证据

两次工作台执行分别为 21.45 和 21.59 秒。16 张 PNG 与两份 JSON 共 18 个文件逐字节一致。独立从落盘 PNG 重算两版 20 个登记测区和四个同图保持，核对原样作者侧车、RAW 身份和错误日志。四项已有工作台评分测试通过。未进行训练或独立验收。

将作者第 9 楼的 Technical WB JPEG 与 XMP 依次保存为 `technical.jpg`、`technical.xmp`，把 Color Balance RGB JPEG 与 XMP 保存为 `warm.jpg`、`warm.xmp`。只有 RAW 重放步骤需要首楼 `published.orf`。分别按证据核对大小和哈希。数据、照片、侧车、完整运行目录与日志保留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
$env:NO_PROXY = '127.0.0.1,localhost'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_playraw_snow_authored_endpoints.py $base "$base/playraw-snow-authored-warmth-source" "$base/playraw-snow-authored-endpoints-new"
~~~

重放脚本接收来源目录、darktable 5.4.1 CLI、空闲的新输出路径三个参数，三条路径使用 ASCII 盘符映射。此前失败发生在脚本输出目录的 `on` 臂，未经修改的 XMP、日志和失败回执均在该目录。正式独立图像、真人自然度、视频及完整软件验收仍待有画质收益的候选。

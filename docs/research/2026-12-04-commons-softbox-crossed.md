# 实拍闪光参考造成的人像和浅色区漂移

用两组新的独立出版照片作参考，在六张目标人像上实测两版映色。对较接近的室内反射闪光组，13 号仅更换参考光线时，六张目标的肤色和浅色区域均超过 3 RGB8 的漂移线。固定减半后仍有六张肤色越线。两组都缺少严格逐像素配准，因此将其纳入实拍参考的敏感性开发对照。 [事前协议](../../experimental/adaptive-reference-20261113/commons-softbox-crossed-protocol.md) · [逐例得分和图件哈希](2026-12-04-commons-softbox-crossed-evidence.json)

## 两组照片能够验证什么

| 来源 | 证据与范围 |
| --- | --- |
| Murmann、Davis、Kautz、Durand 的《Computational Bounce Flash for Indoor Portraits》图 10 | 作者说明左图由顶面反光，右图由彩色窗帘反光。提取 PDF 实际嵌入的 RGB JPEG，只分割照片的两个 491×328 区域，去除文字和中缝。图件未嵌入 ICC，按 sRGB 解码。整图亮度梯度余弦 0.173，估计平移约 −10.07、+6.83 像素，未达到本项目逐像素换灯的准入条件。按室内受控出版对照使用。 |
| Alex（MorrowLess）的《softbox compare》 | 左为可用光，右为柔光箱。相机曝光身份未保留，两幅的姿态、取景和背景都变化。原 JPEG 长度和 SHA-1 与 Commons 一致，含 sRGB ICC。沿中缝分图并统一去掉顶部 324 像素说明，保留两个 2592×3564 的参考。整图梯度余弦 −0.004，按综合压力例使用。 |

Commons 图片使用 CC BY-SA 2.0。论文资料按 MIT 馆藏标记的 CC BY 4.0 及作者的课堂使用声明，在本机研究使用。未上传源图和个人照片。 [摄影者发布](https://www.flickr.com/photos/60966857@N00/2679169708) · [Commons 归档与许可](https://commons.wikimedia.org/w/index.php?title=File:Portraits_with_and_without_softbox_lighting,_by_MorrowLess.jpg&oldid=1207253725) · [MIT 馆藏](https://dspace.mit.edu/entities/publication/1a6c665b-c9ad-428c-851f-2b6e2b25eb01) · [图 10 及原作者说明](https://www.abedavis.com/files/papers/BounceFlash_SIGA16.pdf#page=7)

MIT 公开下载入口返回 429，从同机构文件接口取得可阅读的馆藏副本，收到的 PDF 长度 6,844,001 字节，实际 MD5 `0cbaa91c00143c4618b9f507b5a871c7` 与目录登记的 `a4e4685e2b2271f9dbdda5cc8d6da132` 不同。另取 6,387,099 字节的作者版验证。从两个版本各自嵌入对象中取得的 993×380 图 10 JPEG 逐字节一致，SHA-256 为 `a29e0775a9f3f44b682ae5f25c9bf2d9a7beea6d6e17f075279e1aa14cd18018`。PDF 两份及核对记录都保留本地。

## 真实出片

1.3 和 13 号走正常上传、分析及原尺寸 PNG 导出。每次输入固定目标和一张参考，80% 强度和默认微调相同。先保存出片回执，再读取上轮的目标作者成片和测区。另由真实导出生成 13 号固定减半。此处用实拍参考测试维持目标原色的任务，使用专业修图参考时有对应目标作者后期成片。完整保持门槛是各区域相对原图偏差以及换两种实拍参考的漂移均不超过 3 RGB8。

| 换参考的平均区域漂移 | 1.3 脸部／浅色区 | 13 号脸部／浅色区 | 13 号减半脸部／浅色区 |
| --- | ---: | ---: | ---: |
| 顶面 → 彩帘反射 | 6.62／5.45 | 8.52／5.90 | 4.27／2.94 |
| 可用光 → 柔光箱 | 34.95／47.25 | 10.50／12.98 | 5.26／6.49 |

单位为 RGB8。彩帘组里仅看 13 号的亮近中性色平均漂移会漏掉个案。0480 目标的亮近中性区在顶面和帘反光下分别偏离目标 **7.20** 和 **15.15**，两张成片漂移 **9.01**。0360 的正常 13 号，使用彩帘参考时传出的目标脸部变化在专业修图方向上的投影为 **32.8%**，换用原专业有意编辑参考的响应为 **0.5%**。这些比例只比较目标成片里的方向，不表示应当传播彩帘颜色，也不能把两组的全部输出差异归因于闪光。 [0480 图 10 成片](../../outputs/adaptive-reference-20261113/commons-softbox-crossed-a/0480-curtain-compare.png) · [0360 图 10 成片](../../outputs/adaptive-reference-20261113/commons-softbox-crossed-a/0360-curtain-compare.png) · [0360 室外成片](../../outputs/adaptive-reference-20261113/commons-softbox-crossed-a/0360-outdoor-compare.png)

## 复验与接续

两遍分别耗时 111.66 秒与 110.30 秒，各导出 48 张常规成片和 12 张同图。两遍对照、减半、参考及导出合计 100 张 PNG 逐文件一致。每张同图逐像素保持目标。从落盘图独立复算 108 组测区数据，包括换参考漂移、相对原色误差和有意编辑方向投影。

两组新参考能检查软件对带有真实照明差异的输入是否过于敏感。由于缺少严格配准及逐张相机设置，不能用它们作为单一照明干预的训练标签。本轮未启动训练或生成产品候选。下一次应使用能保留相同构图和相机状态的实拍双图，再用专业修图的正例检查是否同时保住有意改色。完整图片、真实评价和视频产品验收仍在原任务范围内。

复现沿用 [研究环境](2026-12-04-real-reference-regression.md#怎么复现)，添加本机捆绑的 pypdf 目录。将核对过的三个原始文件放在同一目录，命名如脚本内登记。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$source = "$base/commons-softbox-source-v1"
$run = 'experimental/adaptive-reference-20261113/probe_commons_softbox_crossed.py'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py $run $base $source "$base/commons-softbox-crossed-new-a"
& $py $run $base $source "$base/commons-softbox-crossed-new-b" --reverse
~~~

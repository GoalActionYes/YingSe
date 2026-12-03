# 斯坦福彩色 LED 人像公开样本的训练准入

**仍缺少一套能用于本项目开训的实拍配对。** 斯坦福 ISET 的拍摄实验确实用 Nikon D2xs 在多色 LED 下分次拍 RAW。公开档案的两个已核查样本提供每像素光谱重建系数和一条光源谱，文件内没有各灯档独立的相机帧。它适合研究光谱重建，当前的训练准入需要能核对真实拍摄条件的前后图。[数据档案](https://purl.stanford.edu/mv668yq1424) · [原始采集及重建方法，第 3、4 节](https://web.stanford.edu/~jefarrel/Publications/2010s/EI2012_LED_Lighting.pdf)

## 为什么检查这一套资料

现有开发成片显示，13 号可能响应参考本身的灯色，却很少传出作者后期添加的颜色。最近拿到的 Lightroom 发布前后图能测后一项，缺少原始换灯。同一人物的既有实拍组中，有的换灯方向接近有意调色，幅度差异却足以成为训练捷径。原准入仍要求不同拍摄来源、两档实拍、每档共用同一项编辑的开关，以及登记区域上的幅度、方向和有效覆盖。先检查具体文件是否保存了独立灯档，开训价值取决于这一点。[Lightroom 开关实图](2026-12-03-shutter-lucas-shared-grade.md) · [既有真实配对准入](2026-12-03-opposed-capture-edit-admission.md) · [训练和时间门槛](2026-11-24-spatial-condition-design.md)

## 档案实查

斯坦福数字档案的记录版本为 4，公开下载，列 CC BY-ND 3.0。ZIP 的中央目录有七份人像场景 MAT 和七项 macOS 目录记录。抽查两份文件，共 29,965,834 字节的目录和成员区间，保留 248,614,843 字节整包在远端。核对区间、ETag、中央目录、成员头尾、解压长度、CRC 和 SHA-256。两份样本的空间尺寸不同，一份为 536 × 501，另一份为 559 × 683。每像素六个系数配合 29 × 6 光谱基，覆盖 400–680 nm，步长 10 nm。两个文件均只有一个名为 `CCT-6673` 的光源项。检查范围是这两个成员的实际内容，另外五个 MAT 仅核对了目录。未从系数生成额外换灯图片，原始成员留本机。正反序复核的结构化收据一致。[字段和 SHA-256 收据](2026-12-03-stanford-led-archive-evidence.json) · [公开档案元数据](https://purl.stanford.edu/mv668yq1424.json)

也核查了两套摄影测试。No Film School 的同档对照记有锁定白平衡、灰卡和人物，原发布的 S3 域名有证书名称问题，改用同一对象的 AWS 路径入口收到 403。Indie Cinema Academy 的文章仍公开对照成片，免费 RAW 位置只显示旧下载短代码，没有可用的静态原片链接。两处均未取得原件。页面截图可读，足以说明拍摄设计，仍缺相机文件供原位核对。[No Film School 的拍摄设置和原片链接](https://nofilmschool.com/2016/04/led-lights-comparison-review-color-shootout) · [Indie Cinema Academy 的 RAW 说明与对照](https://indiecinemaacademy.com/are-leds-ruining-your-projects-video/#downloads)

## 接续条件

继续使用现有实图筛查误迁移与漏调。这批新增来源不进入训练。补样时按已有试拍协议先完成两组独立人物的 A 灯、相近色温的 B 灯、恢复 A 灯。把浅色材料放在同一画幅，固定机位、曝光和白平衡，并保留原始相机文件。先核对一个脸颊测区和一个浅色材料测区的重复性，再施加同一后期编辑。在设备和人物就绪后，每组按已有估时预留 20–30 分钟。现有的完整画质、独立评估和视频条件继续适用。[采集要求、四态检查及预算](2026-12-03-opposed-capture-edit-admission.md)

## 复核入口

ZIP 来自斯坦福公开存储。目录区间为 `248549307–248614842`，两个成员区间为 `0–12378037` 和 `231090952–248613211`，以包含末字节的 HTTP Range 表示。各次 HTTP 206 的 `Content-Range` 总长一致。用 Python `zipfile` 读取末尾中央目录，按目录的成员偏移读取局部头，`zlib.decompress(block, -15)` 解压 Deflate 数据，末尾数据描述符给出 CRC 和长度。用 SciPy `whosmat` 查变量，再用 `loadmat` 核对 `basis` 和 `illuminant`。本机目录为 `outputs/adaptive-reference-20261113/stanford-led-archive-20261203`。[公开 ZIP 地址](https://stacks.stanford.edu/file/druid:mv668yq1424/MultispectralDataSet3.zip)
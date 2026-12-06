# 三星色卡复现了真实换灯，未匹配轻暖调

此前 SIDD 的 iPhone 原片曝光与索引不一致。这次固定三星 S6 的两档。同档两张在浅灰色块和保护布面上的 RGB8 中位变化均为 `[0, 0, 0]`。换档后四个配对的灰块变化均为 `[+13, +23, +42]`，布面均为 `[+10, +21, +34]`。说明在固定显影下拍摄变化可重复，两地标支持该区的对位。适合保留为强换灯对照。[事前协议和测区](../../experimental/adaptive-reference-20261113/sidd-s6-fixed-light-protocol.md) · [本机对照图](../../outputs/adaptive-reference-20261113/sidd-s6-fixed-warmth-a/warmth/comparison.png)

四张 DNG 均为三星 SM-G925I、ISO 100、约 1/60 秒、f/1.9 和 4.3 mm。原图的 5328 × 3000 CFA 几何、翻转、黑白位和相机矩阵一致，白平衡标签随两档变化。显影固定首帧白平衡、黑白位和曝光，关闭自动白平衡、自动提亮和白点调整，使用同一 sRGB 转换。作者索引将两档分别标为 3200 K 和 4400 K。两个公开 MAT 链接返回 HTTP 403，原服务器入口超时，未完成另一份元数据独立比对。绝对色温沿用发布索引，没有重新测量。四个 DNG 只请求固定归档中的所选成员，共传输 61,440,424 字节。样本及生成图保留本机。[作者数据说明、许可和论文](https://abdokamel.github.io/sidd/) · [作者目录](https://abdokamel.github.io/sidd/dataset.html) · [DNG 固定版本](https://huggingface.co/datasets/MhdMohammadi/SIDD-CC-DNG/tree/6d0169e354f11ce3d98c1ffa214f9acf9d373155/data/train) · [数值、原文件及成片哈希](2026-12-06-sidd-s6-fixed-light-evidence.json)

## 成片怎么读

| 比较范围 | 浅灰块 RGB8 变化 | 浅灰块逐像素平均绝对差 |
| --- | --- | ---: |
| 3200 K 同灯复拍 | `[0, 0, 0]` | 1.49 |
| 4400 K 同灯复拍 | `[0, 0, 0]` | 1.48 |
| 3200 K → 4400 K，四个组合 | `[+13, +23, +42]` | 25.88–26.01 |
| 4400 K 上的固定后期暖调 | `[+12, −3, −13]` | 以暖调增量评分 |

四份照片均通过原局部暖调成片预检。关闭调色时逐像素保持，开启时保护布面保持，有效像素覆盖为 100%。从 4400 K 切到 3200 K，灰块三通道都下降。固定后期暖调在同一灰块上增加红色、减少蓝色。两种变化在四个组合中的方向余弦都是 0.516，编辑幅度是实际换灯的 36.2%。原门槛分别为至少 0.90 和 75%–125%，正反八个换灯方向均未通过。两档同时改变了灰块的亮度和通道比例。这组强换灯仍可用于开发回归。若训练需要近幅度的同区实拍，应继续小幅、近亮度的 A／B／A2 补拍，并同时复核脸颊和浅色物。[补拍及配准方法](2026-12-06-screen-light-capture.md)

## 复现

按数值记录中的 ZIP 成员区间读取固定归档，复用 `fetch_sidd_fixed_cct.py` 的区间验证和 `extract_member`，四个 DNG 和 `receipt.json` 放入本机 `sidd-s6-0001-0004-source`。三星成员名使用 `_DSC_`，旧 iPhone 选择器只匹配 `_IMG_`。每档 150 张，固定取按文件名排序第 1 和第 76 张。初次用旧选择器在中央目录校验处停止，修正文件名匹配后继续，未改变原先定下的照片索引。

以下在仓库根目录执行。RawTherapee 的配置沿用原预检。V 盘未占用时临时用它传递 ASCII 路径。

~~~powershell
if (Test-Path V:/) { throw 'V: is already in use' }
subst.exe V: (Get-Location).Path
try {
    $base = 'V:/outputs/adaptive-reference-20261113'
    $env:PYTHONPATH = "V:/;V:/.tools/tf-convert-env/Lib/site-packages;$base/synclight-real-pixel-input/decoder"
    $env:OPENBLAS_NUM_THREADS = '2'
    $env:OMP_NUM_THREADS = '2'
    & V:/.tools/adaptive-env/Scripts/python.exe -X utf8 V:/experimental/adaptive-reference-20261113/audit_sidd_s6_fixed_light.py `
        "$base/sidd-s6-0001-0004-source" "$base/sidd-s6-fixed-warmth-repro" --warmth
    if ($LASTEXITCODE -ne 0) { throw 'SIDD verification failed' }
} finally {
    subst.exe V: /D
}
~~~

两遍完整显影和暖调输出分别为 9.74 秒和 5.81 秒。报告、四张显影图、暖调图片、图板及两份配置共 20 件逐字节一致。用落盘像素独立复算八个跨灯方向和六个组合的区内平均误差。7 项原暖色预检回归通过。受控色卡结果没有用于候选训练和正式图片验收，未评估肤色和视频效果。[核验脚本](../../experimental/adaptive-reference-20261113/audit_sidd_s6_fixed_light.py)

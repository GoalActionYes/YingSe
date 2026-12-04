# 作者版本未消除 JPEG 重放差异

把本机 darktable 换成作者同版 5.6.2 后，两张发布图仍未过原门槛。内嵌历史与独立侧车的重放继续逐像素一致。5.6.2 和上一轮 5.4.1 的输出平均相差不到 0.005 RGB8，版本差异不足以解释这次发布图的重放偏差。本机用的是 Windows 发行包，作者的操作系统和镜头数据库版本尚未核实。 [事前协议](../../experimental/adaptive-reference-20261113/darktable-author-version-replay-protocol.md) · [同框成片](../../outputs/adaptive-reference-20261113/darktable-562-embedded-replay-20261204-a/compare.png)

| 作者版本 | 5.4.1 对发布图的整图误差 | 5.6.2 对发布图的整图误差 | 5.6.2 对发布图的梯度余弦 | 两个软件版本重放间的整图误差 |
| --- | ---: | ---: | ---: | ---: |
| 首版 | 18.0425 | 18.0412 | 0.2250 | 0.00428 RGB8 |
| 简化版 | 16.7796 | 16.7791 | 0.2283 | 0.00325 RGB8 |

误差用 682 × 1024 图像的逐像素 RGB8 平均绝对差。不同软件版本重放间的单通道最大差均为 16，平均变化很小。坐标不一致时，不能用前两列的误差衡量纯色差，也未达到开启单项色彩平衡对照的门槛。两张无有效历史的 JPEG 均拒绝。 [5.4.1 实际回执](2026-12-04-darktable-embedded-history-replay-evidence.json) · [5.6.2 实际回执](2026-12-04-darktable-author-version-replay-evidence.json)

另外查看了固定位置上的局部位移，未据此改变评分。两张的中央列在上部约偏 −5.8 像素、下部约偏 +5.0 像素，坐标差随位置改变。测量用原比较尺寸，在 `x=170,341,512`、`y=256,512,768` 的九个中心取 176 × 176 灰度块，分别加 Hann 窗后做相位相关。后续若查这组发布文件，应优先验证输出缩放或几何处理，同时保留颜色差未知这一结论。该读数未定位到具体镜头校正模块，也未将图像拟合对齐后重评。

## 复现与复核

官方 Windows x64 包 `darktable-5.6.2-win64.exe` 为 138,844,821 字节，SHA-256 为 `7f7a1eabcd0a1b548dcfacac842c8203fc85a4175697fb09f90bb891c8931edd`。7-Zip 不能直接解此 Inno Setup 6.7 包，改用经校验的 innoextract 670，下载为 928,736 字节，SHA-256 为 `79b69b9b1fcd98f42ccd4b245efdf6a03bcfb674ba6af482f5a46891c9ed4d14`。两者仅在本机忽略目录下载、解包，显影日志确认实际运行 5.6.2。 [darktable 发布目录](https://github.com/darktable-org/darktable/releases/expanded_assets/release-5.6.2) · [解包工具发布目录](https://github.com/UserUnknownFactor/innoextract_win/releases/expanded_assets/670)

正序和逆序的数值一致，四张评分图和图板逐字节一致。另核对内嵌设置与侧车身份，独立复算两版共十处区域误差及两个软件版本间的差异。原件、完整成片和编辑器环境留本机。依赖和盘符映射沿用 [5.4.1 复现环境](2026-12-04-darktable-embedded-history-replay.md#复核与复现)，下例使用同一脚本的版本选项，并为每遍保留新的输出目录。

```powershell
$base='W:/outputs/adaptive-reference-20261113'
$driver='W:/experimental/adaptive-reference-20261113/probe_darktable_embedded_history_replay.py'
$cli="$base/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
& W:/.tools/adaptive-env/Scripts/python.exe $driver $base $cli "$base/darktable-562-embedded-replay-repro" --renderer 5.6.2 --reverse
```

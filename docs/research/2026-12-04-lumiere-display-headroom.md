
# 线性显影保有普通成片丢失的亮色，仍未修正 Velvia 浅袖

读到作者导出管线在压缩至 sRGB 之前的真实浮点值。室外浅袖的 841 个受支持同色像素，和参考中同 RGB8 的像素都在压缩前超出普通 sRGB。上游的亮色差异可以核实，原生 16 位 sRGB 仍会把它压缩掉。用相同三次回放分别读普通 RGB8、RGB16 和压缩前像素，Velvia 浅袖误差为 5.70、5.70、6.51 RGB8。三臂都未通过该方向。 [事前协议](../../experimental/adaptive-reference-20261113/lumiere-display-headroom-protocol.md) · [本机成片对照](../../outputs/adaptive-reference-20261113/lumiere-headroom-result-a/compare.png) · [数值及输出身份](2026-12-04-lumiere-display-headroom-evidence.json)

## 颜色在哪一步合并

同两张已用 RAW、同一公布的浏览器构建、无颗粒无光晕。将照片按原生输出方式生成 16 位 PNG。另在隔离的本机浏览器中，从输出着色器的色域变换前读回相同位置的浮点值，其三通道已在以 sRGB 原色表示的线性坐标，域外值仍可为负或大于一。使用作者输出变换独立重算，六张图相对原生 RGB16 的平均误差都约 0.001 RGB8，第 99 分位约 0.002。16 位 PNG 重新四舍五入为 8 位，与带原生抖动的常规图差值第 99 分位不超过 1。 [作者输出变换](https://github.com/DatanoiseTV/lumiere/blob/5819ecdb67b6b524b26aa00e9f282973a99978b8/web/src/gpu/shaders.ts#L1258) · [原光晕与测区对照](2026-12-04-lumiere-halation-bound.md)

在 2,400 个浅袖像素中，841 个像素的 8 个输入码值在参考整图和目标浅袖分别至少出现 8 次。两侧所有对应像素在压缩前都至少一个通道超过 1。以其中变成 RGB8 (255, 255, 255) 的像素为例，目标 413 个，参考 14 个。压缩前的线性 RGB 中位数分别为 (1.092, 1.004, 1.008) 与 (1.177, 0.966, 0.841)，各通道仍能看出亮度和色彩构成不同。压缩后的原生 16 位里两组红通道中位数相同，另外两通道差异折算到 RGB8 仅约 0.08 和 0.14。结果区分了输出色域压缩和末端位深取整。其他照片、编码路径和物体不宜按本例比例推断。

## 成片说明了什么

每臂使用同一 24,576 个位置、同一直接三次预测器、参考编辑后端点排除和原棋盘块留出。普通 RGB8 与 RGB16 使用各自的显示编码。第三臂采用固定的有符号 sRGB 曲线延展保留域外输入。共同预测编辑后的标准 sRGB，按 80% 混合，用冻结的原生目标成片作离线答案。三臂参考前后配对的留出平均误差都小于 3，目标仍需单独过线。这组比较统一采用直接预测，上一轮全样本三次 LUT 作为历史对照。

| 目标与测区 | RGB8 | RGB16 | 压缩前像素 |
| --- | ---: | ---: | ---: |
| 室外 Velvia 浅袖 | 5.70 | 5.70 | 6.51 |
| 室外 Velvia 浅近中性色 | 4.81 | 4.84 | 3.37 |
| 室外 Portra 浅袖 | 1.59 | 1.56 | 1.05 |
| 室内 Velvia 右脸颊 | 2.24 | 2.30 | 3.05 |
| 四个完整方向通过 | 2／4 | 2／4 | 2／4 |

表中区域误差单位为 RGB8。压缩前像素帮助室外 Portra 浅袖把风格响应由 71.2% 提至 75.1%，使该方向通过。室内 Velvia 右脸误差同时超过 3，导致旧通过方向退步。Velvia 浅袖虽获得更强幅度，颜色偏差仍增大。因此该极亮区的原始信息确实损失，更高位深的同一输出未恢复它，简单更换拟合输入也未达到原联合门槛。此处结束这三种表示的固定三次回放。涉及已知参考前后、显影内部浮点和目标答案的诊断不进入普通双图产品。下一轮有必要优先检查哪些真实输入有可读的亮部附加信息，哪些情况下高亮仅能从可观察的目标场景重新估计。

## 复核与复跑

正反序分别完成 6 张 RGB16、6 份浮点捕获和 13 张普通出片或对照图，按固定名称逐件哈希一致。预测先冻结再读取评分，报告解析相同。另用标量变换复算 1,542 个原生输出像素，逐通道与 RGB16 原件相差至多 1 码值。独立重算 96 项实际图像区域误差及风格响应。研究脚本原有 RGB8 入口仍可逐件重现原六张图，四项现有工作台评分测试通过。显影六张单遍约 15–16 秒，生成预测约 13 秒，评分约 9 秒。原工具、照片、图件和浮点像素均仅保存在本机。

依赖、工具和源文件位置沿用前轮。反序导出与 render 都需加反序选项并使用新目录。先完成两套 render，再分别评分。 [工具准备与本机环境](2026-12-04-lumiere-portrait-stocks.md#核验和复现)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$e = 'experimental/adaptive-reference-20261113'
$tool = "$b/lumiere-portrait-tool-20261204"
$source = "$b/pixls-creator-gold200-source-a"
$playwright = "$b/negs-same-exposure-source/playwright-runtime/package/index.js"
$edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
$base = "$b/lumiere-no-halo-native-a"
$parent = "$b/lumiere-no-halo-result-a"
$wide = "$b/lumiere-headroom-wide-recheck"
$pre = "$b/lumiere-headroom-pre-recheck"
$out = "$b/lumiere-headroom-recheck"
$py = './.tools/adaptive-env/Scripts/python.exe'
node "$e/export_lumiere_portrait_stocks.cjs" $tool $source $wide $playwright $edge --no-grain --no-halation --native-16bit
node "$e/export_lumiere_portrait_stocks.cjs" $tool $source $pre $playwright $edge --no-grain --no-halation --pre-display
& $py "$e/probe_lumiere_display_headroom.py" render $base $wide $pre $parent $out
& $py "$e/probe_lumiere_display_headroom.py" score $base $wide $pre $parent $out
~~~

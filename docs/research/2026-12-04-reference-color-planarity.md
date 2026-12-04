# 局部颜色混合关系未能稳定识别有意暖调

2026-12-04。用普通参考照片中不同亮暗位置的 RGB 判断是否开启了已知暖调。一次真实换灯或后期调色都可能改变这些颜色关系。在 16 张主测试参考中只判对 **2 张**，其中 13 张未作判断。成片完整通过 **0／4**，四个原先通过的白幕稳定性检查失守。结束这项固定读数。 [事前协议](../../experimental/adaptive-reference-20261113/reference-color-planarity-protocol.md) · [结果和哈希](2026-12-04-reference-color-planarity-evidence.json)

## 检查了什么

局部光照下，同一种材质的漫反射与镜面反射在理想线性 RGB 中共同落在一个平面上。此处测每一块像素偏离平面的程度。与旧高光交点试验相比，这次不求灯光颜色，只看局部 RGB 样本能否近似由两个颜色成分相加产生。块内做 4×4 均值，以减少单像素噪声对读数的直接影响。已有显影、压缩、不同材质交界和多光源都可能让实测偏离理想关系。 [反射模型出处](https://www.cvl.iis.u-tokyo.ac.jp/~ki/open/green-card/ikeuchi-papers/8-separation.pdf) · [已失败的高光交点](2026-11-19-reference-highlight-anchor.md)

合成线性混料的读数约为 5.5×10⁻¹⁶，施加事前固定的红通道曲线后为 0.0773。单一颜色方向的合成图被判为无法测量。实际照片沿用两档真拍光照、同款暖调开关及 PNG 和 JPEG85。MIT 与 Gros 按整个拍摄来源轮流留出。主来源的 PNG 开关判对 1／8，JPEG 判对 1／8。Beyond RGB 的 8 张均回退到 13 号。这个闭集对照事先知道暖调配方，所测的是给定单张参考时能否找到该打开配方的条件。 [固定照片与原尺寸基础成片](2026-11-30-shared-warm-look-shading-bend.md)

## 实际成片

| Gros 人像各区的开态换灯偏差 | 原 13 号 | 候选 |
| --- | ---: | ---: |
| PNG 左白幕 | 2.05 | 10.39 |
| PNG 右白幕 | 2.36 | 16.64 |
| JPEG 左白幕 | 1.96 | 6.64 |
| JPEG 右白幕 | 2.39 | 13.21 |
| JPEG 两颊中较大的偏差 | 12.33 | 2.58 |

单位为 RGB8 平均绝对误差。JPEG 基础灯开态正确匹配既定配方，另一档因可测块不足沿用 13 号，所以脸颊局部改善和白幕不稳定同时出现。PNG 基础灯开态误判为关态，完整丢失暖调。Gros 的八份参考中五份未达到 32 块要求，MIT 两种编码共八份都因另一来源的校准数据不完整而回退。没有按结果降低支持门槛。 [本机 JPEG 对照](../../outputs/adaptive-reference-20261113/reference-color-planarity-a/gros/jpeg/compare.png) · [本机 PNG 对照](../../outputs/adaptive-reference-20261113/reference-color-planarity-a/gros/png/compare.png)

## 核验与去留

正序与反序运行分别用时 25.97 秒和 25.25 秒。各生成 24 张候选、6 张同图、6 张对照板和 3 个 JSON，39 件逐文件相同。使用逐块特征值分解独立复算 24 张参考的有效块、读数和判断，重读 30 张实际输出及同图，复算 28 个区域的偏差、迁移响应与换灯漂移。

当前读数在一组真实人像上缺乏稳定覆盖，在保住单个区域时也会退化其他区域。下一次投入应有新的来源独立证据，例如同一摄影师在两个不同画面上的真实调色、实拍换灯和对应目标成片，避免继续替换旧的颜色统计。独立封存图未使用，软件尚无可验收的彩色升级。

从仓库根目录使用[原开发归档和环境](2026-12-03-reference-log-edge-style.md#去留决定及复核)，运行以下命令。媒体与成片留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$driver = 'experimental/adaptive-reference-20261113/probe_reference_color_planarity.py'
$python = '.tools/adaptive-env/Scripts/python.exe'
& $python $driver $base "$base/reference-color-planarity-recheck-a"
& $python $driver $base "$base/reference-color-planarity-recheck-b" --reverse
~~~

# 参考图中的轻微编辑可在另一个场景产生明显效果

用已有的草叶、雪地作者参数做真实开关对照。把同一张参考的两态分别按六种固定取景、三种文件条件处理，看通常可见的 RGB 是否仍有区别。10 份参考共 180 条读数，零条逐像素相同。有 6 条无损参考的最大差在 4 RGB8 以内，均来自雪地参数应用到客厅的两个灯档。0／20 个跨景方向出现严格相同参考下的目标冲突。4／20 个出现有共同近似输入的目标冲突，来自客厅两档向复印室两档交叉。 [事前协议](../../experimental/adaptive-reference-20261113/reference-crop-edit-observability-protocol.md) · [本机参考中点和目标原生开关](../../outputs/adaptive-reference-20261113/reference-crop-edit-observability-20261206-c/compare.png)

| 参考与保存方式 | 参考两态平均差 | 参考两态最大差 | 复印室 0 应改区变化 | 复印室 4 应改区变化 |
| --- | ---: | ---: | ---: | ---: |
| 客厅 0，无损全图 | 0.131 | 3 | 7.955 | 13.229 |
| 客厅 4，无损全图 | 0.128 | 6 | 7.955 | 13.229 |
| 客厅 4，无损中心裁切 | 0.081 | 2 | 7.955 | 13.229 |
| 客厅 4，无损右上裁切 | 0.078 | 2 | 7.955 | 13.229 |

误差为 RGB8 码值。复印室 0 和 4 的应改区分别有 1,181 和 1,628 个像素。六条近似参考中，无损全图有一条，其余五条来自裁切。JPEG 解码在这批素材上产生了更大的局部差异，最接近的六条中没有 JPEG。局部读数也包含编码对像素的影响，不能直接衡量编辑是否更容易识别。 [20 个方向和复验摘要](2026-12-06-reference-crop-edit-observability-evidence.json)

## 对普通双图的含义

客厅 0 的两态全图可以构造同一张整数中点，分别离两张真参考最多 1 和 2 码值。如果普通输入被允许落在这一误差范围内，那么此中点配复印室 4 目标时，两种期望效果不能同时满足 3 RGB8 的要求，同一份成片至少有一种解释的区域误差不低于 6.61 RGB8。真实两态本身仍有区别，原始输入上的普遍可辨识性未由这个结论决定。

已有全尺寸普通 13 号结果可供参照。此四方向里，跟随参考开关在复印室应改区产生的投影为 −0.38% 至 −0.20%，未编辑参考的保色区误差仍有 28.68–33.40 RGB8。旧输出既漏掉了真实编辑，也引入了与编辑无关的颜色。之后筛选普通双图方法时，可先用原来已证明可重放、参考颜色有覆盖的四个草叶正例验证方向，再用这四个雪地近似方向单列敏感性。继续用原画质门槛。该证据用于选择应测试的情形，尚未提供自动准入信号或产品候选。 [雪地旧版开关](2026-12-05-equalizer-crossed-capture.md) · [草叶正控](2026-12-05-equalizer-crossed-positive-coverage.md)

## 复核和本机复现

正序 9.16 秒，反序 9.19 秒，两份 JSON 和 21 张 PNG 逐字节一致。另从冻结输入独立复算全部 180 条参考读数，并从保存的图核对 4 个目标方向的应改色区和共同参考中点。4 项既有评分工作台测试通过。首遍正反序读数一致但回执键顺序不同，固定写出顺序后使用新目录复验。照片、完整成片与运行环境保留本机。

沿用[已有研究环境](2026-12-06-rank-conditioned-log-chroma.md#本机复现)，在仓库根目录运行，使用两个尚不存在的目录：

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$research = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$research/probe_reference_crop_edit_observability.py" $base "$base/reference-crop-edit-observability-repro-a"
& $py -X utf8 "$research/probe_reference_crop_edit_observability.py" $base "$base/reference-crop-edit-observability-repro-b" --reverse
~~~

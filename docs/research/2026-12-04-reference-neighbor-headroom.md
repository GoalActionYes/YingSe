
# 普通参考的邻域高光估计未改善跨场景成片

在普通工作台中，用未饱和邻居的颜色比例估计参考的单通道高光，并把估计后的颜色只交给 13 号参考分析。现有八个换灯与风格回归完整通过 0／8，两个人像的六个参考状态完整通过 0／6，均与原 13 号相同。Velvia 的两张目标成片逐字节沿用原输出。结束这套固定的邻域高光估计。 [事前协议](../../experimental/adaptive-reference-20261113/reference-neighbor-headroom-protocol.md) · [本机成片](../../outputs/adaptive-reference-20261113/reference-neighbor-lumiere-a/compare.png) · [数值与版本身份](2026-12-04-reference-neighbor-headroom-evidence.json)

## 为什么试补高光

上一轮在真实显影管线内确认，Velvia 浅袖 841 个有足够样本支持的同色像素，输出前仍有颜色差异。现有照片可能在这些像素附近保留未饱和样本。本轮根据两个未饱和通道和邻域颜色估计第三通道。选择只允许改一个触顶通道、两个已知通道足够吻合、周边有足够亮部样本的像素。保持估计颜色的比例缩放进可显示范围，原模型及手动调色、预览和导出链保持原流程。高光恢复的公开实现常用于 RAW。同一原理直接用在已显影图片上时，保留通道也可能已经被色域压缩改变，邻域还可能跨不同材质。 [真实输出前后比较](2026-12-04-lumiere-display-headroom.md) · [darktable 高光恢复原理](https://docs.darktable.org/usermanual/development/en/module-reference/processing-modules/highlight-reconstruction/#highlight-reconstruction-methods)

## 用真实浮点核对能估回多少

浮点数据在离线评分才读取。普通双图只收到目标和当前参考。下表用两张无胶片图核对已改像素，记录它们对应的真实裁切前颜色。比例误差为线性通道除以三通道总和后的平均绝对误差。

| 照片 | 算法选中像素 | 其中实际域外 | 浅色测区选中像素 | 线性色度比例误差，原图 → 估计 |
| --- | ---: | ---: | ---: | ---: |
| 室内人像 | 3,870 | 3,656 | 白墙 60／7,700 | 0.00881 → 0.00475 |
| 室外人像 | 7,142 | 5,910 | 浅袖 483／2,400 | 0.00634 → 0.00750 |

室内选中的颜色可得到局部改善，室外调色参考的选中像素平均反而更远。浅袖大部分像素没有满足估计条件。未选区逐像素未变。已知裁切前像素可以用于核验估计，从两个通道与周围颜色观察仍不足以在这两幅图上稳定恢复。

## 正常工作台出片

已有实图组的 20 张不同参考中只有 6 张进行了估计，24 张软件成片中 16 张沿用原输出，8 张改变。原 19 项通过的区域／动作检查均保持，未新增任何通过项。合并目标换灯的分项后共 207 项。MIT 目标换灯残差最大值 20.85 → 20.52 RGB8，仍远超 3。屏幕补光的整组输出逐像素不变。 [固定实图基线和减半对照](2026-12-04-real-reference-regression.md) · [既有减半数值](2026-12-04-reference-native-pixels.md)

| Lumière 用例 | 13 号误差 | 邻域估计误差 |
| --- | ---: | ---: |
| 无胶片参考 → 室内白墙 | 13.76 | 13.58 |
| Portra 参考 → 室内白墙 | 5.76 | 5.78 |
| Velvia 参考 → 室外浅袖 | 5.10 | 5.10 |
| Velvia 参考 → 室内右脸颊 | 7.49 | 7.49 |

误差以 RGB8 码值计量。室内 Velvia 右脸仍在反向变化。这里的微小变化没有解决错误调色，也不能代替人评。停止固定的单触顶邻域恢复与参考输入预处理。后续要优先验证一条能直接区分参考的物体色和有意风格、并能反馈到目标局部的线索。现有反例继续用于开发，普通双图的画质提升、独立评价和视频验收仍待完成。

## 复核与复跑

已有实图两遍分别用时 72.33 秒、59.98 秒，24 张普通 PNG、7 张同图及 8 张图板一致。Lumière 两遍分别用时 16.86 秒、16.90 秒，6 张普通 PNG、2 张同图和 1 张图板一致。两套报告均解析相同。复算 30 条人像局部误差或风格投影，分别检查了 20 张不同参考的调色覆盖、无估计时的原输出及九项同图。五项合成检查覆盖无触顶、全白、不足支持及已知单通道剪切，四项已有工作台评分测试通过。

从研究仓库根目录启动，以此前已有的环境和素材按两个新输出目录复跑。反序对照增加反序参数。 [工作台环境](2026-12-04-real-reference-regression.md#怎么复现) · [人像图和浮点路径](2026-12-04-lumiere-display-headroom.md#复核与复跑)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$e = 'experimental/adaptive-reference-20261113'
$py = './.tools/adaptive-env/Scripts/python.exe'
$factory = 'probe_reference_neighbor_headroom:neighbor_headroom_workbench'
& $py "$e/verify_real_reference_regression.py" $b "$b/reference-neighbor-regression-recheck" --factory $factory
& $py "$e/probe_reference_neighbor_headroom.py" "$b/lumiere-no-halo-native-a" "$b/lumiere-portrait-stocks-verified-a" "$b/lumiere-headroom-pre-display-a" "$b/lumiere-portrait-stocks-fixed-a" "$b/reference-neighbor-lumiere-recheck"
~~~

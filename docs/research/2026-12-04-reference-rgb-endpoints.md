# 排除参考图颜色端点改善一处原色，反转同组风格

检查参考图里的 RGB 极端值是否把现场受光误当成风格。候选沿用 13 号的 256×256 分析，只跳过至少一个 RGB 通道为 0 或 255 的参考像素。计算中仍使用原 Y′CbCr 分桶、目标分析、模型权重和 80% 强度。当参考没有端点色，或所有像素都在端点上时，沿用原统计。与先前直接数原尺寸像素不同，本轮只改变同一缩图上的取样范围。 [事前协议](../../experimental/adaptive-reference-20261113/reference-rgb-endpoints-protocol.md) · [实图回归](2026-12-04-real-reference-regression.md)

## 成片结果和决定

| 比较项 | 13 号 | 排除端点 |
| --- | ---: | ---: |
| 完整通过的开发方向 | 0／8 | 0／8 |
| 通过的区域检查 | 19／187 | 19／187 |
| Fuji 金属人目标，未加风格时整图偏差（RGB8） | 24.39 | 8.02 |
| 同组整图新增风格，占预期变化 | 63.9% | −133.8% |
| 屏幕补光第 2 段，右白幕关闭态偏差（RGB8） | 76.67 | 75.79 |
| MIT 目标换灯残差最大值（RGB8） | 20.85 | 19.72 |

固定减半的对照重新核对输入与基线后沿用前一轮评分，区域 32／187，完整方向 0／8，MIT 目标换灯残差最大 10.40 RGB8。排除端点在 MIT 多过一项左墙开启时增量检查，同时失去一项灰色测区关闭时的换参考灯检查。七个同图保持，八张使用无端点参考的普通成片与旧版逐文件一致，其他 16 张发生变化。 [固定减半证据](2026-12-04-reference-native-pixels.md)

20 个不同参考中 14 个含端点，Fuji 金属人目标使用的标准参考约 71.1% 像素被排除，而同一参考施加作者风格后的缩图没有端点。排除端点大幅改变了前一张参考的成片。对照两张参考的实际风格增量，整图与浅色测区都反向。浅色区的增量误差从 6.97 升到 12.91 RGB8。两轮成片均未达到现有画质门槛，继续变更固定取样缺少依据。保留成片和反例，结束固定端点排除。仍需找到能区分后期与实拍底色的额外信息。 [Fuji 成片](../../outputs/adaptive-reference-20261113/reference-rgb-endpoints-a/fuji-hk-metal.png) · [屏幕补光成片](../../outputs/adaptive-reference-20261113/reference-rgb-endpoints-a/screen-zoom_video2.png) · [MIT 房间成片](../../outputs/adaptive-reference-20261113/reference-rgb-endpoints-a/mit-target-relit.png)

## 验证与复现

两次正常导出和评分分别用时 62.49 和 62.45 秒。每遍导出 24 张普通 PNG、7 张同图 PNG 和 8 张图板，39 份逐文件一致。解析后的导出回执相等，区域数值和判定一致。以 NumPy 独立选出像素后重新分桶，5 个合成输入及 20 张实拍参考都与候选一致，覆盖无端点、混合和无可选像素。另从实际保存的 PNG 复算重点分区和两臂换灯最大残差。既有工作台和区域直方图 9 项测试通过。此轮仅使用开发素材，无新训练或软件接入。 [数值和文件哈希](2026-12-04-reference-rgb-endpoints-evidence.json)

从研究仓库根目录沿用[实图回归环境](2026-12-04-real-reference-regression.md#怎么复现)。

~~~powershell
$script = 'experimental/adaptive-reference-20261113/verify_real_reference_regression.py'
$factory = 'probe_reference_rgb_endpoints:reference_interior_workbench'
& $py $script $base "$base/reference-rgb-endpoints-new-a" --factory $factory
& $py $script $base "$base/reference-rgb-endpoints-new-b" --factory $factory --reverse
~~~

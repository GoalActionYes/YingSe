# 显示压缩前的颜色可保真回放，跨场景拟合仍有偏色

2026 年 12 月 5 日。用 darktable 提取两张实拍照片进入 Filmic 前的线性数据。两张未编辑底图回放误差均小于 0.001 RGB8。给白砖墙人像的开态回放对齐胶片颗粒取值后，误差从 1.629 降到 0.000516 RGB8。随后只用另一场景的开关态数据估计颜色变化，两个目标依然不合格。 [事前协议](../../experimental/adaptive-reference-20261113/film-stock-working-state-protocol.md) · [实际图板](../../outputs/adaptive-reference-20261113/film-stock-working-grain-20261205-a/compare.png) · [证据](2026-12-05-film-stock-working-state-evidence.json)

## 回放差异从哪里出现

用原生私有配置分别重放 RAW 关态及开态，四张 PNG 像素与归档一致。取 Filmic 模块入口的 Float32 图，带显影软件写出的线性 Rec.2020 ICC 另存，再执行原 Filmic 与适用的 Grain。正序和逆序采到的对应浮点状态一致。以四像素步长对比原生与另存重导入，开态在 Filmic 入、出两侧均值差都小于 0.000003 个线性值单位。主要回放残差出现在这两侧之后。 [原版处理顺序](https://docs.darktable.org/usermanual/5.6/en/overview/workflow/process/) · [固定版调试输出](https://docs.darktable.org/usermanual/development/en/special-topics/program-invocation/darktable/)

| 同一作者开态回放 | 原浮点 TIFF 文件名 MAE／P99 | 颗粒取值匹配后 MAE／P99 |
| --- | ---: | ---: |
| 白砖墙人像 | 1.629／6 | 0.000516／0 |
| 暗场人像 | 0.518／4 | 0.362／3 |

单位为 RGB8，回放条件为平均误差 ≤0.5 且 P99 ≤2。darktable 从输入文件名计算胶片颗粒偏移。本轮用同一 TIFF 字节匹配该偏移，保留颗粒和全部后置渲染。白砖墙回放通过，暗场人像仍有少数像素超过 P99 门槛。此差异仍待解释。 [固定版本 Grain 源码](https://github.com/darktable-org/darktable/blob/release-5.6.2/src/iop/grain.c#L391-L425)

## 同样的样式在另一张照片上仍然估不准

通过目标关态回放控制后，实际候选读取另一张照片的参考前后浮点状态，以及目标未编辑浮点状态。样式变化用规则冻结的三次多项式表达，继续使用 80% 强度、原分区与评分。候选输出后才加载目标期望用于评分。匹配胶片颗粒是对已保存候选的补充控制，不重新拟合颜色。

| 目标测区 | 上一轮色卡误差 | 浮点参考拟合误差 | 浮点拟合的风格幅度 |
| --- | ---: | ---: | ---: |
| 暗场整图 | 4.68 | 7.20 | 24.4% |
| 暗场脸颊 | 7.60 | 9.62 | 26.0% |
| 暗场浅袖 | 20.36 | 25.53 | 17.0% |
| 白砖墙人像整图 | 8.45 | 18.19 | 219.8% |
| 白砖墙人像脸颊 | 9.86 | 23.03 | 109.9% |
| 白砖墙 | 9.85 | 16.05 | 202.3% |

误差上限仍为 3 RGB8，风格幅度范围仍为 75%–125%。白砖墙的正确中间数据能几乎原样回放，来自另一场景的估计依然明显过蓝。暗场浅袖只带出约 17% 风格。两张成片即使单独看颜色指标也不通过。上一轮色卡效果优于这次跨场景预测，保留这组正反对照。结束以替换颜色坐标或调整三次拟合为主的路线。本轮仅诊断渲染与场景间估计，自动调色软件和独立验收未升级。 [色卡成片](2026-12-05-film-stock-atlas.md)

## 复验

两次完整试验约 125 秒和 129 秒，本机原始浮点阶段、候选 PNG 和主评分回执一致。补充颗粒控制两遍的 PNG 和指标一致，TIFF 文件的指纹变化来自 ICC 头部的创建时间。独立逐像素比较确认四对 TIFF 的浮点数据相同，复算六项区域误差及幅度。四项既有工作台测试通过。初次取样时旧库保存的是另一临时盘符，重绑定私有副本后才通过原生图逐像素复核。照片及中间件留本机。

沿用[色卡研究依赖](2026-12-05-film-stock-atlas.md#复验)，另把本机的 `rlpixtuner-dependencies-v1/tifffile-2025.5.10-py3-none-any.whl` 追加到 Python 模块搜索路径，指纹见数值证据。示例的 `Q:/` 代表本机试验输出根。

~~~powershell
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
$cli = 'Q:/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe'
& $py -X utf8 "$r/probe_film_stock_working_state.py" 'Q:/' $cli 'Q:/working-state-repro-a'
& $py -X utf8 "$r/probe_film_stock_working_state.py" 'Q:/' $cli 'Q:/working-state-repro-b' --reverse
& $py -X utf8 "$r/probe_film_stock_grain_seed.py" 'Q:/' $cli 'Q:/working-state-repro-a' 'Q:/working-grain-repro-a'
& $py -X utf8 "$r/probe_film_stock_grain_seed.py" 'Q:/' $cli 'Q:/working-state-repro-b' 'Q:/working-grain-repro-b' --reverse
& $py -X utf8 -m unittest test_warmth_development_workbench
~~~

# 底图与成片共用 Filmic，仍未修复跨场景偏色

上一轮去掉了成片上叠加的 Sigmoid，未调底图仍用 Sigmoid。本轮在两个已使用的 RAW 开发例上，给底图套用与作者开态相同的 Filmic 参数。作者开态保留上一轮已经核验的成片。该干预检验两端的显示曲线差异能否解释白砖墙与暗场人像的迁移失败。两种方法仍各为 0／2 完整通过。 [事前协议](../../experimental/adaptive-reference-20261113/leniwiec-common-filmic-protocol.md) · [本机成片](../../outputs/adaptive-reference-20261113/leniwiec-common-filmic-20261205-checked-a/compare.png)

| 目标及测区 | 13 号开态误差，原底图 → Filmic | 配对重放开态误差，原底图 → Filmic | 配对重放风格幅度，原底图 → Filmic |
| --- | ---: | ---: | ---: |
| 暗场整图 | 16.08 → 15.34 | 6.72 → 6.22 | 34.3% → 27.9% |
| 暗场脸颊 | 15.43 → 14.79 | 10.46 → 10.10 | 31.7% → 21.5% |
| 暗场浅衣袖 | 29.06 → 27.43 | 26.36 → 26.10 | 15.0% → 14.9% |
| 白砖墙人像整图 | 47.78 → 48.41 | 16.99 → 20.09 | 185.9% → 231.5% |
| 白砖墙人像脸颊 | 56.36 → 56.29 | 22.25 → 26.18 | 119.7% → 143.1% |
| 白砖墙 | 58.75 → 59.61 | 14.77 → 20.59 | 166.4% → 224.4% |

误差单位为 RGB8 MAE，上限 3，风格幅度须为 75%–125%。统一曲线后，13 号普通双图在未编辑参考下的白墙误差仍为 51.27，旧底图为 49.23。配对重放的未编辑状态逐像素保持，参考侧留出误差分别为 1.49 和 1.65，仍未能保证异场景。暗场衣袖的风格响应不足，白墙重放反而过量。每个分项使用上一轮固定坐标及同一 80% 强度，目标标准按新底图重新合成。目标标准与测区用于出片后的离线评分。 [数值与文件身份](2026-12-05-leniwiec-common-filmic-evidence.json)

原作者 Tone Equalizer 参数记录为 preserve details 关闭，对应不对亮度蒙版做邻域滤波。现有素材无法支持把该邻域滤波归为偏色来源。原生私有库复现旧底图后，在新底图中只用 Filmic 替换 Sigmoid。检查确认默认色彩校准仍运行、其余底图模块调用次数一致。首次预检发现以禁用实例导入 作者样式会覆盖默认色彩校准，改为在私有导入中只保留 Filmic 条目，通过模块核验后才评分。 [darktable 手册](https://darktable-org.github.io/dtdocs/en/module-reference/processing-modules/tone-equalizer/) · [5.6.2 参数定义](https://github.com/darktable-org/darktable/blob/release-5.6.2/src/iop/toneequal.c#L150-L180)

连续两项原生曲线干预均未达到联合门槛，结束用显示曲线差异解释这组迁移失败。保留参考前后配对作为能区分两种失效的开发控制。它消除了未调参考带来的无故偏色，却不能保证把更完整的编辑带到不同场景。下一个画质试验需要提供既有方法缺少的、能跨场景验证的编辑信息，并同时检查脸颊和浅色表面。课程版和独立验收状态没有改变。

## 复现与核验

两遍约 36 秒和 35 秒。反序复跑 13 张 PNG 逐字节一致，另 4 张原生 PNG 逐像素一致，差异限于 ICC 色彩配置块。JSON 解析内容一致，字段次序影响文件哈希。独立重读成片核对 36 项误差与幅度，4 项既有评分相关测试通过。完整成片与原件留本机。

沿用[上一轮本机环境、暗场及砖墙原件](2026-12-05-leniwiec-single-mapper.md#复现)。将研究输出根映射到可用 ASCII 盘符，设定上一轮的 Python 模块路径。这里以已映射到 `Q:/` 为例。

```powershell
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
$cli = 'Q:/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe'
& $py "$r/probe_leniwiec_common_filmic.py" 'Q:/' $cli 'Q:/leniwiec-common-filmic-repro-a'
& $py "$r/probe_leniwiec_common_filmic.py" 'Q:/' $cli 'Q:/leniwiec-common-filmic-repro-b' --reverse
& $py -m unittest -q test_warmth_development_workbench
```

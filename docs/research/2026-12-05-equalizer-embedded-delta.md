# 已知作者操作可以在目标 PNG 上重放草叶调色

从已经核验的参考 PNG 读取 darktable 色彩均衡器的单项操作，将操作应用于另一场景已经导出的 PNG。草叶编辑在两间房、两档实拍灯光全部通过原有区域判据。复印室两个目标曾因供体前后图覆盖不足未能通过，此次在已知操作下通过。雪地编辑在复印室两档仍失败。直接导出与扣除关闭态后导出，在本轮所有测试中逐像素一致。 [事前协议](../../experimental/adaptive-reference-20261113/equalizer-embedded-delta-protocol.md) · [实际成片](../../outputs/adaptive-reference-20261113/equalizer-embedded-delta-20261205-e/compare.png)

此前两个单参考识别方案都未能从普通参考像素区分草叶编辑与真实换灯。此次参考来自已冻结且有明确操作历史的本地 PNG。参考文件的较早关闭态与除去元数据后仍逐像素相同的文件均拒绝。每个房间由另一间房提供记录，人像由复印室提供记录。推理读取目标 PNG 像素和参考的单项已知参数。目标 RAW、原生答案、定点脸颊和白色测区只在评分或原先原生对照生成中出现。 [原先识别结果](2026-12-05-equalizer-matched-light-recognition.md) · [色彩均衡器官方说明](https://docs.darktable.org/usermanual/development/en/module-reference/processing-modules/color-equalizer/)

| 检查 | 联合通过 | 要点 |
| --- | --- | --- |
| 草叶和真实换灯 | 4／4 | 复印室应改色区误差为 0.59、2.13 RGB8，幅度为预期的 97.4% 和 97.8%。客厅分别为 1.26、1.08 RGB8。 |
| 雪地和真实换灯 | 0／2 | 两组有风格信号的复印室对应误差为 4.87、5.97 RGB8，超过 3 码值。环境光一组中性色误差为 3.43 RGB8。 |
| 雪地客厅仅保色 | 2／2 | 两组只有 0、5 个应改色像素，单列为保色负例。 |
| 两种人像编辑 | 2／2 | 两颊误差为 0.22–0.66 RGB8，浅色物料为 0.55–0.64 RGB8。只有一张原始人像。 |

结果说明草叶编辑的两个反向案例可以在目标已经出片后复现。这两个方向在从供体颜色近似拟合时失败，在提供实际操作时通过。雪地给到正确操作仍超线，说明本次 PNG 重放和 RAW 原生答案存在差异。工作色域、原先上游处理和其他环节的影响尚未区分。

未开启编辑的 5 张 PNG 经该固定流程逐像素保持原样，且差分重建没有触发额外截断。按事前规则结束扣除关闭态的分支。保留直接重放作为给定真实配方的开发对照，供以后筛选普通双图推断时核对方向与保色。普通文件能否从视觉内容辨认这些操作仍缺少证据，对可任意修改的元数据也尚无可信准入。未接入产品。正式独立素材、真人评价和视频沿用原门槛。

## 复现与复核

两遍原生出片和评分用时分别为 42.76 和 39.80 秒。两遍完整数值与 60 张规范化 PNG 同哈希。另直接从落盘成片复算 300 个区域误差和 60 个方向幅度，并核对每组联合结果。已有工作台 4 项回归通过。上传小型数值摘要。带编辑的原生 PNG 和去除元数据的像素副本留在本机。 [数值和哈希](2026-12-05-equalizer-embedded-delta-evidence.json)

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
$cli = "$b/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
$env:PYTHONPATH = "Q:/;$r;Q:/.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;Q:/experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& $py -X utf8 "$r/probe_equalizer_embedded_delta.py" $b $cli "$b/equalizer-embedded-delta-repro-a"
& $py -X utf8 "$r/probe_equalizer_embedded_delta.py" $b $cli "$b/equalizer-embedded-delta-repro-b" --reverse
& $py -X utf8 -m unittest discover -s $r -p 'test_warmth_development_workbench.py'
~~~

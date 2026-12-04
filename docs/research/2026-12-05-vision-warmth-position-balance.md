# 平均换序分数找回部分暖调，实拍换灯的误染仍在

原对照中视觉模型连续 48 次优先选择第一张照片。用已保存的正反序分数，对「逆向图比当前参考更像原始拍摄」的两个分差取平均，再以零为界决定原色、已知暖调或回退。合成控制确认该平均能抵消固定首位偏好。此次沿用同一模型输出、同一配方和画质门槛，重新生成目标成片。 [事前规则](../../experimental/adaptive-reference-20261113/vision-warmth-position-balance-protocol.md) · [此前位置偏好的成片与证据](2026-12-05-vision-warmth-inversion.md) · [平衡展示顺序的研究](https://aclanthology.org/2024.acl-long.511/)

| 开发输入 | 判对 | 原色或暖调的完整画质 |
| --- | ---: | ---: |
| MIT，PNG／JPEG | 2／4、2／4 | 0／2 |
| Gros，PNG／JPEG | 3／4、1／4 | 0／2 |
| Beyond RGB 压力组，PNG／JPEG | 3／4、2／4 | 0／2 |

总计判对 **13／24**。有意暖调 8／12 判对，2 个误作原色，2 个分数持平回退。未编辑输入 5／12 判对，剩下 7 个持平回退至 13 号。四个主开发组合各含四个参考状态，合计 8／16 判对。开／关分差随正确方向移动的对照共 9／12，仍不能达到绝对判定及成片要求。压力组不用于判定主组合通过。 [逐项分数和区域误差](2026-12-05-vision-warmth-position-balance-evidence.json)

| 实际出片 | 13 号原有误差 | 换序平均后的误差 |
| --- | ---: | ---: |
| Gros PNG 原灯左脸颊，有意暖调 | 10.88 | 0.00 |
| Gros JPEG 原灯左脸颊，同款有意暖调 | 11.43 | 6.98 |
| Gros PNG 换灯左脸颊，未编辑 | 4.44 | 4.44 |
| MIT PNG 换灯左白墙，未编辑 | 15.68 | 15.68 |
| MIT PNG 换灯左白墙，有意暖调 | 12.54 | 0.00 |

误差单位为 RGB8 MAE，原区域上限为 3。末行对单张成片的误差为零，因为它选择并渲染了已登记的编辑配方。未编辑参考仍回退到偏色成片，两张参考之间墙面的正确风格响应只有 66.6%，低于 75% 下限。Gros 原灯有意暖调的分数在 PNG 为 +0.25，在 JPEG 为 −0.125，实际成片一个选中配方，一个选择保留原图。不能只看 PNG 开态的改善或模型选择准确率。 [Gros PNG 成片](../../outputs/adaptive-reference-20261113/vision-warmth-position-20261205-a/gros/png/compare.png) · [Gros JPEG 成片](../../outputs/adaptive-reference-20261113/vision-warmth-position-20261205-a/gros/jpeg/compare.png) · [MIT 白墙成片](../../outputs/adaptive-reference-20261113/vision-warmth-position-20261205-a/mit/png/compare.png)

结束固定视觉判断的顺序平均方案。两个展示顺序的连续分数比只看最终选择保留了更多信息，但现有实际样例仍会打平漏判或因编码选到另一种成片。证据适用于本机模型、当前问题和封闭的已知暖调。继续推进须有可核验的新增线索，且先证明能在独立于选型的开发拍摄来源上，同时识别真实换灯和有意编辑。现有同内容逆向对照保留用于筛查。课程版本、软件算法与正式独立素材均未参与改动。

## 复现

两遍 30 张 PNG 与两份 JSON 逐字节一致。独立从分数复算 24 个分支，逐像素核对它们来自原图、固定配方或历史 13 号出片，再从落盘 PNG 独立复算 112 组区域、灯档与输出组合的误差和风格幅度。四项原工作台测试通过。未加载新模型或新权重。原运行回执记录本机协议文件的 CRLF 字节哈希。Git 统一协议换行为 LF，重新检出时该字段会随字节变化。沿用[本机视觉模型的研究环境](2026-12-03-vision-warmth-intent.md#去留与复现) 及原逆向判断的两份分数。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/vision-advisor-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_vision_warmth_position_balance.py" $b "$b/openstill-look-intake-source" "$b/vision-warmth-position-repro-a"
& $py -X utf8 "$r/probe_vision_warmth_position_balance.py" $b "$b/openstill-look-intake-source" "$b/vision-warmth-position-repro-b" --reverse
& $py -m unittest -q test_warmth_development_workbench
~~~

# 灰度对应限制了误染，也丢掉了有效的局部调色

保持 13 号原本的调色方向，只让它在灰度特征匹配且颜色方向一致的位置生效。树木和天空的原有正向变化全部归零。四组未编辑参考的保色改善，全图等改色量与只用位置置信度的对照也都通过。四组真实作者的有意编辑均未通过，七组可对齐的外部展示也无完整通过。结束这套固定规则，保留正常的 13 号输入与输出。 [事前范围与门槛](../../experimental/adaptive-reference-20261113/matched-direction-scope-protocol.md) · [数值与文件身份](2026-12-05-matched-direction-scope-evidence.json)

## 画面上的变化

| 用例 | 原 13 号的颜色变化 | 加方向约束后的成片 |
| --- | --- | --- |
| 树木 | 树的绿向 +17.68，人物测区误染 31.99，路面误染 26.80 | 三项均为 0，逐像素回到目标。两种等改色量对照同样回到目标。 |
| 天空 | 绿向 +13.14、蓝向 +16.32，人物测区误染 40.14 | 正向风格与人物误染同时归零。两种等改色量对照同样回到目标。 |
| 水面 | 去橙方向为 −5.90，白衣误染 21.61 | 水面与白衣均未改变。去橙要求仍未实现。 |
| 远处建筑 | 亮度方向 −3.01，白鞋误染 7.16 | 白鞋保持，建筑测区亮度和冷向均为 0。 |
| SAGE 湖边 | 对展示成片的脸部差为 61.27，浅色区差为 15.34 | 脸部差 59.24，仍朝反方向，浅色区差增至 18.60。等量全图减弱的脸部差为 58.63。 |
| SAGE 海岸 | 对展示成片的脸部差为 26.97，浅色区差为 19.35 | 脸部差升至 52.46，浅色区差升至 46.86。两个等量对照也严重退化。 |

前四行的误染基准为目标原图。后两行以作者展示成片的 80% 混合图作比较。颜色读数和误差以 RGB8 计。两类分数不能混算。JarvisAura 的局部要求来自公开图例，案例图格仅约 84 × 91 像素，保色测区由项目提前固定。SAGE 的第八组花树示例因尺寸不一致保留成片、缺区域分数。 [本机树木五列对照](../../outputs/adaptive-reference-20261113/matched-direction-scope-20261205-a/local/trees/compare.png) · [本机海岸五列对照](../../outputs/adaptive-reference-20261113/matched-direction-scope-20261205-a/gallery/867/compare.png)

树木、天空、水面的所有目标块都低于预设的 0.65 匹配门槛。方向检查因此没有参与这三组成片的取舍。建筑图有 728 像素接受了非零权重，预先指定的建筑测区仍没有权重。在原尺寸画廊中，湖边和海岸的方向权重确实改变了输出，但未同时保住脸部、浅色与参考风格。这个结果足以结束当前灰度匹配和颜色确认的组合。后续要继续估计局部颜色，应先举出普通参考里能支持所需方向的新增证据，并保留湖边反向和海岸退化作为对照。

## 复现与验收范围

冻结 13 号 80% 强度的既有输出，权重 SHA-256 为 `d8d8e6727a44100e6fedb11b605a17e33afc675de7448d4ebcf6d24d492ad4c9`。新增离线处理读取普通目标、参考和该基线成片，全部出片落盘后才读取作者结果及评分区域。现有 DINOv2-small 文件身份和三份输入回执在结果里固定。三条干预的全图平均绝对改色量在量化前相同，落盘后最大组内差约 0.158 RGB8。出片像素均在原图和 13 号的通道取值之间。

正序用时 58.33 秒，反序 45.16 秒。100 份 PNG 和两份结果记录逐字节相同，回读重算 76 份可评分出片。12 份有归档的同图输入逐像素保持，合成检查验证同向、反向和同图。既有评分工具的四项测试通过。原工作台与软件版本沿用已有交付。三套素材均用于开发，正式独立画质、真人和新候选视频验收仍待有效候选。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:HF_HUB_OFFLINE = '1'
$env:USE_TF = '0'
$py = '.tools/vision-advisor-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_matched_direction_scope.py" $b "$b/matched-direction-scope-recheck-a"
& $py -X utf8 "$r/probe_matched_direction_scope.py" $b "$b/matched-direction-scope-recheck-b" --reverse
& $py -X utf8 -m unittest discover -s $r -p 'test_warmth_development_workbench.py'
~~~

用仓库原有运行目录执行。凑齐冻结文件后只使用本机模型。复核灰度匹配时调用探针的 `weights` 读取置信度和方向权重，用既有图例的 `CASES` 取对应测区。完整图像与环境保留本机。

# VCG 的中间特征仍会把实拍换灯读成有意暖调

此前 VCG 的完整色表已经在实拍人像上失败。这次绕过它的扩散色表，单独检查训练过的 ReferenceNet 注意力差分。与通用 CLIP 池化条件比较，两者使用同一灰色锚图、同一校准和同一出片规则。ReferenceNet 读到编辑变化，但在白墙和人像两份来源内部，真实换灯都占到照明与编辑判定之间的区间。按事前规则，两折不能校准，全数回退原出片。CLIP 判对 4／16 项主参考，仍在三张未编辑人像上误开暖调。两臂完整画质通过均为 **0／4**。 [事前协议](../../experimental/adaptive-reference-20261113/vcg-reference-edit-evidence-protocol.md) · [VCG 论文](https://openaccess.thecvf.com/content/ICCV2025/papers/Shin_Video_Color_Grading_via_Look-Up_Table_Generation_ICCV_2025_paper.pdf) · [完整 VCG 此前的实际成片](2026-11-21-vcg-first-grade.md)

## 换灯改变了本应用来认出暖调的分数

每个校准来源含同一风格配方在两种真实照明下的开关。用该来源的关、开类均值确定轴，0 对应关态均值，1 对应开态均值。事前关闭上限为 0.25，开启下限为 0.75。下表为校准用的固定 PNG 读数，真实换灯发生在第三、四列。

| 特征与来源 | 原灯未编辑 | 原灯加暖 | 换灯未编辑 | 换灯加暖 | 可用于另一来源 |
| --- | ---: | ---: | ---: | ---: | --- |
| CLIP，MIT 白墙 | 0.024 | 0.807 | −0.024 | 1.193 | 可以 |
| CLIP，Gros 人像 | −0.531 | 0.573 | 0.531 | 1.427 | 否 |
| ReferenceNet，MIT 白墙 | −0.395 | 0.764 | 0.395 | 1.236 | 否 |
| ReferenceNet，Gros 人像 | −0.340 | 0.627 | 0.340 | 1.373 | 否 |

ReferenceNet 的同一风格开关分数在两个来源各自朝正确方向移动，但仅换灯也把关态分数从负值推到 0.34–0.40。这里检验的是同一条编辑方向能否支持一张普通参考的判断。有一组成对参考时可以看到相对变化，而产品收到的单张参考没有该对照。CLIP 在白墙上的校准可用，移到人像后，四张 PNG 都被判成应当加暖，JPEG 也有一张未编辑参考误开。两个压力来源都回退。

## 成片里看到什么

Gros PNG 换灯参考照的左颊，CLIP 将未编辑成片偏差由 4.44 增至 6.98 RGB8。有意加暖帧本身达到既定配方输出，但它和未编辑参考得到同一张成片，真正切换参考时暖调响应成为零。ReferenceNet 的 32 张成片保持原 13 号像素，因此也保留了这处未编辑偏色和已有风格不足。这个对照再次说明，画质需要同时看两张成片的起点、结果和差异。 [Gros 人像 CLIP 成片](../../outputs/adaptive-reference-20261113/vcg-reference-edit-evidence-20261205-a/clip/gros/png/compare.png) · [MIT 白墙 ReferenceNet 成片](../../outputs/adaptive-reference-20261113/vcg-reference-edit-evidence-20261205-a/referencenet/mit/png/compare.png)

这次排除的是本机固定 VCG 注意力差分的全位置均值和既定分数轴。它保留了组内开关变化，却没有通过固定照明变化的检查。继续更换本试验的分支阈值缺少依据。下一步需要以不同来源、真实作者编辑的目标成片验证新增信息能否同时支撑方向和保色。闭集里事先给定一款配方，结果不能外推到未知风格。第三方合并权重沿用既有复核的身份和精度，候选软件、独立验收集、人评和视频不参与。

## 本机复现

加载原 VCG 的冻结 CLIP、VAE 及 ReferenceNet，读取 16 个注意力块，不运行扩散色表。灰色锚的自身差在两条特征支路均逐元素为零。两次运行分别约 71.67 和 59.81 秒，含权重核验、参考提取、渲染和评分。 [权重和本机加载细节](2026-11-21-vcg-model-loading.md) · [数值和核验摘要](2026-12-05-vcg-reference-edit-evidence.json)

两遍共 82 个结果文件逐件同哈希，包括 64 张成片、16 张图板和两份报告。另从实际保存的 PNG 重算两臂 64 次原图、暖调或回退选择，独立复算 608 个区域误差及投影分值。4 项既有工作台评分测试通过。

从仓库根目录运行，原图、权重和完整成片仅在本机保存。第二遍使用新输出目录及 `--reverse`。

~~~powershell
$r = 'experimental/adaptive-reference-20261113'
$b = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/ModFlows-audit/vendor;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:USE_TF = '0'
$env:HF_HUB_OFFLINE = '1'
$py = './.tools/vision-advisor-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_vcg_reference_edit_evidence.py" $b "$b/vcg-reference-edit-evidence-repro-a"
& $py -X utf8 "$r/probe_vcg_reference_edit_evidence.py" $b "$b/vcg-reference-edit-evidence-repro-b" --reverse
& $py -X utf8 -m unittest -q test_warmth_development_workbench
~~~

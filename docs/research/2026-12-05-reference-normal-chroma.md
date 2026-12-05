# 表面朝向未能区分现场换灯和后期暖调

在复印室和人像的 16 张实拍与编辑对照上，分别用亮度和估计材质解释颜色，再加入由单图深度生成的表面朝向。朝向能减少部分照片的颜色拟合误差，但真实换灯以后继续加暖，也会使这项改善变大。两次跨来源校准均无法建立符合原门槛的阈值，16 张全部弃判。结束根据这项固定几何读数选择暖调的路线。 [事前协议](../../experimental/adaptive-reference-20261113/reference-normal-chroma-protocol.md) · [原实拍换灯和共同暖调](2026-11-30-shared-warm-look-shading-bend.md)

## 同一构图的四种状态

读取既有 Depth Anything V2 深度梯度生成的朝向和 Marigold 表面色。只使用当前参考图的估计和 RGB，先分开拟合与留块预测，再量颜色残差。没有给预测器看同场景原片、目标答案或人工测区。这里的法向是由单图深度算出的方向代理。 [法向已有来源及验证](2026-12-05-phasr-capture-edit.md) · [表面色已有来源及验证](2026-12-03-intrinsic-warm-edit-separation.md) · [Depth Anything V2 作者方法](https://github.com/DepthAnything/Depth-Anything-V2)

| PNG 参考 | 原灯未编辑 | 原灯加暖 | 换灯未编辑 | 换灯加暖 |
| --- | ---: | ---: | ---: | ---: |
| MIT 复印室 | 0.77% | −0.08% | 8.34% | 19.27% |
| Gros 人像 | 0.19% | 0.75% | 0.16% | 0.82% |

表内为添加朝向后留块红蓝色差 MAE 的相对降幅，负数表示拟合变差。该降幅衡量现有特征能解释多少图内色差，不能直接当作调色精度。复印室换灯后的已有亮度与材质模型误差为 0.08462 对数单位，加入朝向后为 0.07757。继续加暖后，添加朝向前后分别为 0.12833 和 0.10360，因而降幅更大。人像四档的降幅均不到 1%，而测量像素均超过 38,000。 [复印室误差图板](../../outputs/adaptive-reference-20261113/reference-normal-chroma-20261205-a/mit-residuals.png) · [人像误差图板](../../outputs/adaptive-reference-20261113/reference-normal-chroma-20261205-a/gros-residuals.png)

用于判定的分数为该降幅取负。用 MIT 校准时，最低有意编辑分数减最高未编辑分数为 −0.1850。用 Gros 校准时该差为 −0.0065。两次均低于事前规定的 +0.02。单张 RGB 红蓝中位数对照也没有得到可用阈值。各组照片有足够支持，合成控制能复现植入的朝向依赖，给响应整体加常数也不改变残差。这些结果说明当前朝向读数与拍摄或编辑原因的关系在两个来源间不稳定。 [全部读数与文件身份](2026-12-05-reference-normal-chroma-evidence.json)

## 接续和复验

没有达到进入实际成片比较的前置门槛，未生成新候选。应保留在已知操作时能做准确重放的证据，并把后续投入集中到能在普通参考中独立验证的新增信息。若来源只能支持已有参考的局部对照或特定格式，需要如实标明覆盖范围。正式独立照片、真人评价和视频验收仍待画质候选。 [已知配方能做到的效果及覆盖边界](2026-12-03-certified-library-look.md)

正序和反序各用 1.12 秒、0.70 秒，计时包括归档校验、CPU 拟合和图板，未重跑归档模型。两张 PNG 与 JSON 三个文件跨顺序哈希一致。用增广最小二乘解复算 16 张照片的留块误差和两个校准差，核对对应原图逐像素一致。四项原工作台测试通过。原照片、预测数组及图板留本机。

~~~powershell
$b='outputs/adaptive-reference-20261113'
$r='experimental/adaptive-reference-20261113'
$env:PYTHONPATH=".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$env:USE_TF='0'
$env:HF_HUB_OFFLINE='1'
$py='.tools/vision-advisor-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_reference_normal_chroma.py" $b "$b/reference-normal-chroma-recheck-a"
& $py -X utf8 "$r/probe_reference_normal_chroma.py" $b "$b/reference-normal-chroma-recheck-b" --reverse
& $py -X utf8 -m unittest discover -s $r -p 'test_warmth_development_workbench.py'
~~~

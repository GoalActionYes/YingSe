# 匹配亮度后，JPEG 噪声关系未能分开实拍欠曝和后期压暗

用同一手机的会议室、办公桌两组实拍及 DAST 五组人像，调出中央亮度匹配的数字暗帧。28 个实拍及数字读数有足够亮度带，但拟合斜率全部为非正，无法用它区分暗帧来历。用高频能量除以亮度的对照只在未重存的一组人像配对上判对，重存后也失效。接到既有曝光选择后，66 个输入全部沿用亮度匹配。结束这项固定读法。 [事前方案](../../experimental/adaptive-reference-20261113/reference-exposure-noise-slope-protocol.md) · [数值和复验](2026-12-05-reference-exposure-noise-slope-evidence.json)

## 在哪里失效

在光子噪声模拟中，数字增益固定为 0.60，两类暗帧的线性平均亮度相差约 0.000007，拟合得到的数字与实拍模拟斜率比为 0.612，符合预期。未加噪声的控制弃判。实际 JPEG 中，纹理、机内降噪、显影与量化都可能改变高频残差。单凭反向 sRGB 编码无法得知各因素贡献。 [sRGB 相机噪声的成像研究](https://openaccess.thecvf.com/content/CVPR2022/papers/Kousha_Modeling_sRGB_Camera_Noise_With_Normalizing_Flows_CVPR_2022_paper.pdf)

| 留出的拍摄资料 | 斜率正确分开的配对，原样／再存 | 方差除以信号正确分开的配对，原样／再存 |
| --- | ---: | ---: |
| DAST 五个人像采集组 | 0／5、0／5 | 1／5、0／5 |
| 手机两组室内相机对照 | 0／2、0／2 | 0／2、0／2 |

所有配对的中央绿色中位数精确相同。室内两组为 95 和 35 RGB8。三组 DAST 原图与暗帧宽度分别为 796 和 797。初次几何检查因此提前退出。在正式运行前统一采用各自原尺寸和中央 80% 区域，保留整张图读数。亮度配平表示绿色中位数相等，局部颜色和压缩仍可不同。各帧至少有 3 个亮度带，独立复算了全部 28 项带符号斜率，说明无法得到读数出在斜率条件。 [本机同亮度三联图](../../outputs/adaptive-reference-20261113/reference-exposure-noise-slope-20261205-a/phone-matched.png)

方差除以信号的手机校准中位数为实拍 3.69×10⁻⁶、数字 2.51×10⁻⁶，DAST 则分别为 5.59×10⁻⁶、1.80×10⁻⁵，方向相反。判据按相机分数至少为数字分数的 1.10 倍实现。采用报告所述的另一种百分比口径，即数字分数不超过相机分数的 90%，此处门槛去留相同。留出结果不足以用该量判断参考的摄影意图。

## 实际出片与验证

两条读数各重放 66 个已有的完整人像出片选择。相机来源读数无法形成一致的零曝光判断，两条均选原亮度匹配档，132 张选中成片与对应归档逐字节相同。原有四个作者方向保留，五个开发组合仍完整通过 0 个。正、反序分别耗时 54.92 和 46.00 秒，133 张程序产出的 PNG 和两份回执一致。另从保存文件核对全部选择和区域分数，四项既有评分测试通过。 [本机五列出片](../../outputs/adaptive-reference-20261113/reference-exposure-noise-slope-20261205-a/compare.png) · [原来可选的曝光档位](2026-12-05-exposure-residual-selection.md)

这次确认了一个具体边界。用 JPEG 里的同类高频残差推测曝光来源，在这两套相机素材上没有可迁移的标尺。后续应先找到具有来源证据、并能保留真实作者明暗变化的观测，再投入新的出片候选。独立素材保持封存，软件画质、真人评价和完整视频验收仍按原目标执行。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:USE_TF = '0'
$env:HF_HUB_OFFLINE = '1'
$py = '.tools/vision-advisor-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_reference_exposure_noise_slope.py" $b "$b/reference-exposure-noise-slope-recheck-a"
& $py -X utf8 "$r/probe_reference_exposure_noise_slope.py" $b "$b/reference-exposure-noise-slope-recheck-b" --reverse
& $py -X utf8 -m unittest discover -s $r -p 'test_warmth_development_workbench.py'
~~~

相机照片、完整成片及个体数据均留在本机。脚本复用固定旧曝光候选和研究环境。

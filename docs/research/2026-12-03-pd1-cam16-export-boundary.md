# 同一项 CAM16 调色可以从 sRGB 成片重放，两版映色的跨场景表现

2026-12-03。为确认 Lightroom 混合光案例的高误差是否只能归因于成片缺少显影信息，本轮找到了两组完整原片、作者参数和发布 JPEG。先验证一项全局调色能否越过 sRGB 导出边界，再用产生的同款前后图检查现有软件。两张照片均登记为开发素材。

## 发布成片与导出后重放

舞台图为 Stefan Chirila 的 `S7_00463.ARW`，户外马车图为 `2010_MONTR_033.NEF`。编辑者 PD1 在同一讨论帖中使用 RawTherapee 5.10-462-gd563de36b 发布了两张原尺寸成片及各自的 PP3。本机 5.13 按各自作者参数重放，输出尺寸和 ICC 与发布 JPEG 相同。在长边 768 的预览上，两图分别相差 0.579 和 0.301 RGB8。该结果确认了文件配对和外观接近程度，软件版本和 JPEG 编码仍有差异。[舞台原片与许可](https://discuss.pixls.us/t/artifacts-when-using-dynamic-range-reduction-in-rawtherapee/15155) · [马车原片](https://discuss.pixls.us/t/rawtherapee-processing-challenge/42647/35) · [马车成片与参数](https://discuss.pixls.us/t/rawtherapee-processing-challenge/42647/36) · [舞台成片与参数](https://discuss.pixls.us/t/rawtherapee-processing-challenge/42647/37)

两份作者设置不同。对照中固定舞台配置的整个 `Color appearance` 段，在两张 RAW 上分别开关。舞台保留作者原设定，马车沿用自己的其他设置并借用舞台的色彩外观段。然后用两张关闭态的 16 位 `RTv4_sRGB` PNG 重做开关，保持 ProPhoto 工作空间和输出 ICC。关闭图重导出 MAE 为 0.0014 和 0.0026 RGB8，绝对通道误差第 99 百分位均约 0.004，满足事前身份控制。比较以显影开启图为预期，所有测量在原尺寸进行。亮近中性区域从显影关闭图按事前固定的亮度和通道差筛出，舞台和马车分别有 1,637、1,813,869 个像素。[事前协议](../../experimental/adaptive-reference-20261113/pd1-render-stage-protocol.md)

| 场景 | 显影开关整图变化 | 导出后整图误差 | 亮近中性误差 | 亮近中性响应 |
| --- | ---: | ---: | ---: | ---: |
| 舞台 | 5.356 | 0.331 | 0.029 | 99.9% |
| 马车 | 7.139 | 0.129 | 0.013 | 99.9% |

变化和误差为 RGB8，响应是导出后变化在原显影变化方向上的投影。两张图的整图响应为 96.7% 和 100.1%。舞台仍有 0.129% 的整图像素误差超过 12 个色阶，马车无这类像素。两遍 16 位 RGB 像素、结果报告和两张对照面板哈希一致。本例用的是已知参数、16 位成片和特定全局设置，继续保留此前其他模块和图像的反例。[舞台四态](../../outputs/adaptive-reference-20261113/pd1-rawtherapee-render-stage-v1/dance/comparison.png) · [马车四态](../../outputs/adaptive-reference-20261113/pd1-rawtherapee-render-stage-v1/horse/comparison.png)

## 映色按普通图片出片

两套软件都使用当前目标照片的关闭态和另一张照片的单张参考，80% 强度。参考依次采用关闭态和开启态。软件输入为普通 RGB8 PNG，预期目标后图只参与评分。将未加同款 CAM16 的参考作为控制，可以测出软件仅凭异场景照片会把目标调成什么样。将两次出片相减，再和目标的预期调色方向比较，可以观察实际保住了多少同款编辑。[事前协议](../../experimental/adaptive-reference-20261113/pd1-workbench-protocol.md)


下表为亮近中性区域。误差单位是 RGB8。增量响应 100% 表示从参考开关传到目标的变化符合预期方向和幅度。误差门槛为至多 3 RGB8，正向参考有变化时还须保有 75%–125% 响应。

| 目标 | 版本 | 参考关闭时相对目标原状的变化 | 参考开启时相对目标预期的误差 | 亮近中性增量响应 |
| --- | --- | ---: | ---: | ---: |
| 舞台 | 1.3 | 14.09 | 29.11 | -1.1% |
| 舞台 | 13 号 | 12.90 | 19.76 | 20.9% |
| 舞台 | 13 号等效半强度 | 6.54 | 17.93 | 10.5% |
| 马车 | 1.3 | 44.44 | 35.32 | -2.3% |
| 马车 | 13 号 | 16.98 | 15.95 | 70.3% |
| 马车 | 13 号等效半强度 | 8.42 | 7.54 | 35.2% |

六种版本和输入方向组合均未同时满足整图和亮近中性条件。舞台的 13 号整图与预期差 19.94 RGB8，马车为 27.90 RGB8。13 号接收到了部分同款编辑，且两个方向的响应有明显差异。等效减半压低了异场景参考造成的变化，也把舞台亮近中性区对同款编辑的增量响应从 20.9% 降到 10.5%。两版的同图导出均保持逐像素一致。[舞台工作台成片](../../outputs/adaptive-reference-20261113/pd1-workbench-v1/dance-compare.png) · [马车工作台成片](../../outputs/adaptive-reference-20261113/pd1-workbench-v1/horse-compare.png)

两种颜色环境中，同一个已知全局操作都能从普通成片重放，其效果难以由当前两版自动推断。对这组素材，先补足风格推断和背景干扰的联合验证，再判断新方案值不值得做成候选。开发对照保留参考逐一开关和宽松强度对照，以免把整体少调当作改善。这里只验证两个开发来源及亮近中性色，没有肤色评估、人评和视频验收。

## 复现

把两份 RAW、两份 PP3 和两份 JPEG 放在本机研究目录 `pd1-rawtherapee-sources-20261203`，命名和 SHA-256 以渲染脚本中的 `SOURCES` 为准。RawTherapee CLI 沿用 5.13 Windows 原有研究安装。Windows 下选一个空闲盘符，把项目路径临时映射为 ASCII 路径，从该盘运行显影脚本。映色验证可以回到原项目路径执行。[RAW 渲染脚本](../../experimental/adaptive-reference-20261113/probe_pd1_render_stage.py) · [工作台验证脚本](../../experimental/adaptive-reference-20261113/probe_pd1_workbench.py) · [RawTherapee 5.13](https://github.com/RawTherapee/RawTherapee/releases/tag/5.13) · [研究 Python 环境](2026-12-03-shutter-lucas-shared-grade.md#复验)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$cli="$base/rawtherapee-sky-pair-v1/runtime/RawTherapee_5.13_win64_x86_64_release/rawtherapee-cli.exe"
& .tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_pd1_render_stage.py "$base/pd1-rawtherapee-sources-20261203" $cli "$base/pd1-render-stage-new"
& .tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_pd1_workbench.py "$base/pd1-render-stage-new" "$base/pd1-workbench-new"
~~~

舞台原作者要求署名、非商业和相同方式共享。本轮将素材、作者参数与实际成片留在本机，Git 只保存脚本、协议、结果数值和文件指纹。


工作台依次按舞台、马车和马车、舞台两个顺序运行。12 张正常 PNG 导出、8 张评分派生图和数值报告哈希一致。数值文件保留实际执行时的协议哈希，提交前统一了文本换行并清理末尾空行，复现时可直接核对成片和分区读数。显影边界和软件比较使用各自事前协议，所有不通过的方向均保留。[完整测量与文件指纹](2026-12-03-pd1-cam16-export-boundary-evidence.json)

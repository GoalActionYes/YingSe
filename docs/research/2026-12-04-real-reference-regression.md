# 跨场景调色的实拍回归入口

将已用的 8 个方向并入同一轮工作台出片和评分。Fuji 作者前后图检验真实风格是否传过来。屏幕补光人像检验仅变更参考的现场灯光时，目标肤色和白幕是否偏离。MIT 房间再切换目标的实际灯档，检查软件有没有抹掉目标本来的受光变化。连拍、灯档和编码变体均保留原来源关系。此批素材已用于开发，后续独立验收另用保留素材。[事前协议](../../experimental/adaptive-reference-20261113/real-reference-regression-protocol.md)

## 复验结果

13 号按原序和反序各导出 24 张普通参考成片和 7 张同图成片。24 张逐像素复现历史正常成片，7 张同图保持原始像素。透明边修复候选 `f066f95` 用相同的不透明输入出片。三次运行的 31 张 PNG 和 8 张对照图板共 39 个文件哈希一致，187 个区域检查的误差及通过状态相同。另从导出文件和归档测区独立复算两项 MIT 右墙换灯误差，与报告一致。[数值、版本与文件哈希](2026-12-04-real-reference-regression-evidence.json)

13 号及透明边候选均有 0／8 个方向满足本轮联合条件。透明边修复解决的是隐藏颜色干扰，在这批不透明照片上没有产生新画质变化。后续普通双图候选应在这批固定反例上同时检查风格增量和现场光干扰，再进入完整开发验证。当前阶段交付的是可复跑的比较入口和实际对照，未启动训练。独立图片、自然评价及完整视频验收仍待达标候选。

## 三个可查看的成片问题

| 场景 | 13 号结果 | 后续候选需要同时检查 |
| --- | --- | --- |
| 用樱花参考调人像，仅切换参考是否应用 Classic Chrome | 最终脸部变化在预期方向的投影为 86.2%，但参考从标准切到风格版实际传出的增量只有 33.1%。标准参考已经让脸部偏离原图 13.32 RGB8。 | 先控制无编辑参考的偏差，再检查新增风格幅度。 |
| 屏幕补光第 2 段，使用未经暖调的实拍暗参考 | 右白幕偏差 76.67 RGB8。 | 保住目标浅色材料，同时检查对参考暖调开关的响应。 |
| MIT 房间切换目标实际灯档 | 两张目标的右墙在相同无编辑参考下，新增误差之差最大为 20.85 RGB8。 | 调色后仍须保有目标原先的两档灯光差异。 |

三个案例可查看参考、原目标、旧版、候选和离线预期。投影为 100% 指在预期变化方向上的响应等量，还需单独检查偏色和亮度误差。[Fuji 人像对照](../../outputs/adaptive-reference-20261113/real-reference-regression-a2/fuji-portrait.png) · [屏幕补光对照](../../outputs/adaptive-reference-20261113/real-reference-regression-a2/screen-zoom_video2.png) · [MIT 房间对照](../../outputs/adaptive-reference-20261113/real-reference-regression-a2/mit-target-relit.png)

## 怎么复现

使用现有本机研究环境和三个原档案，从研究分支的仓库根目录执行。结果目录必须为新目录。软件通过常规上传、分析和 PNG 导出取得成片，预期图和测区在评分阶段才读取。使用连续研究目录中的评分代码比较不同工作树。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$py='.tools/adaptive-env/Scripts/python.exe'
$script='experimental/adaptive-reference-20261113/verify_real_reference_regression.py'
& $py $script $base "$base/real-reference-regression-checked"
& $py $script $base "$base/real-reference-regression-reverse" --reverse
~~~

其他候选先在自身工作树调用脚本的 `--phase render --factory 模块名:工厂函数`。工厂接收独立会话目录并返回本机工作台服务。跨工作树使用绝对素材和结果路径，以候选工作树的相对导入路径加载其渲染代码。成片目录生成 `exports.json` 后，在研究目录用同一脚本、同一素材目录和候选结果目录加 `--phase score`。首次尝试直接在透明边候选工作树评分时，成片已经导出，评分因当地缺少肤色测区所需的本机模型而中止。改用研究工作树评分后跑完。

结果目录的 `results.json` 保留每项误差、风格投影和相对 13 号的变化，包括原来通过而候选失守的区域。图像、测区、工作台会话和权重留在本机。

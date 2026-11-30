# 固定灰阶仍无法从 13 号成片分离现场灯光与后期暖色

把同一张中性灰阶图作目标，用一间房未编辑的两档实拍参考分别走 13 号。换灯相对原档令暖色曲线分数变动 +3.010，超过同一灯档开关后期暖调产生的 +0.674。在另一灯档，后期暖调的分数变化反向，为 −0.518。三折都未得到能区分两类的阈值。结束从 13 号灰阶输出曲线辨认这款暖调的路线。[事前协议](../../experimental/adaptive-reference-20261113/reference-neutral-chart-response-protocol.md) · [本机室内参考成片](../../outputs/adaptive-reference-20261113/reference-neutral-chart-response-a/mit-charts.png)

## 为什么需要固定灰阶

前期从真实人像成片读颜色时，目标肤色、背景和灯光会同时影响结果。这次把目标固定为相同的六档中性灰，使用两种左右排列。13 号仍按普通工作台入口接收一张参考和一张目标、分析、导出原尺寸 PNG，固定 80% 强度和默认手动设置。原图、编辑开关、真值和人工范围没有进入工作台推理。三个拍摄来源和全部参考已在前期用于开发。[真实人像的旧读数](2026-11-21-gros-response-supervision.md) · [旧人像明暗问题](2026-12-01-portrait-intent-scope.md)

每档测线性红蓝比的对数。最初计划使用高亮与低亮的平均差。把原登记的 `golden-hour` 调色表直接应用到灰阶时，六档读数介于 0.19515 和 0.25926，亮暗两组对消后仅为 0.01003，低于预定 0.02。这个版本在生成 13 号输出前停止。六档本身呈现中间多档更暖、两端较弱，随后在工作台出片前固定一个不同的读数。对所有位置共同偏暖和沿灰阶线性变化扣除后，比较完整六档与调色表剩余曲线的接近程度。直接回放该表为 1，两组线性增益经 RGB8 取整再测分别为 −0.294 和 +0.294，达到事前规定的绝对值上限 0.5。这个检查只确认读数能响应固定表，并不证明能判断真实成片的编辑意图。[已登记调色表](2026-11-30-openstill-look-supervision-intake.md)

## 成片和失败范围

| 普通工作台的灰阶输出 | 正序同灯开关，基准灯档／另一档 | 正序仅换灯，关态／开态 | 两种布局可测数 |
| --- | ---: | ---: | ---: |
| MIT 复印室 | +0.674／−0.518 | +3.010／+1.818 | 16／16 |
| Beyond RGB 静物 | +1.470／+0.605 | +1.442／+0.577 | 16／16 |
| Gros 人像 | 缺测 | 缺测 | 2／16 |

表中数值是无单位的曲线投影差。MIT 与 Beyond RGB 的出片都可测，但各自两档的未编辑区间与后期暖调重叠。仅这两个来源组成的一折仍无法校准，对冷调和暗部提亮也没有有效阈值。Gros 的主试验参考在最暗图块有通道低于预先设定的 16 RGB8，两种排列的最低通道在 12–15，原有范围保留。其余两折受人像缺测限制。三种读数在 24 个布局和参考组合中均无预测，按协议计为 0／24。底层只有 12 张不同的主试验参考，不能将两个排列视作独立照片。[本机人像灰阶成片](../../outputs/adaptive-reference-20261113/reference-neutral-chart-response-a/gros-charts.png) · [上轮实拍换灯与暖调重叠](2026-11-30-global-warm-light-look-overlap.md)

左右反转保持了每档到图中心的距离和相邻灰阶关系，结论只覆盖这两种排列。Beyond RGB 仍是压力对照，没有达到实拍灯与后期暖调近似的原准入门槛。所有输出的分析路径都已记录。EGM 复核要求保留这些限制、逐折阈值状态、其他风格缺测和量化增益控制。本轮说明 13 号已经输出的颜色曲线仍混有拍摄变化，无法靠这项读数稳定识别编辑。要继续做彩色候选，需验证不依赖旧渲染结果的参考证据，或使用能确认有意编辑的配对素材做离线监督，再检验普通两图成片。软件、训练、独立评价、真人和视频验收仍在各自原有阶段。

## 复现

两次主试验用时 67.03、59.67 秒。每次经正常接口导出 48 张原尺寸 PNG 及两份同图。核对身份后 48 张全部走空间网格，两份同图逐像素保持。两遍 58 份产物逐件哈希一致。独立从落盘 PNG 重读有效范围、复算 34 张有效成片读数和各折判断。工作台已有 4 项相关测试通过。测试使用已有权重、室内实拍与既有样本，没有下载或训练。输出目录和完整 PNG 保留本机。[数值和哈希](2026-12-01-reference-neutral-chart-response-evidence.json)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
$env:NO_PROXY = '127.0.0.1,localhost'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_reference_neutral_chart_response.py $base "$base/openstill-look-intake-source" "$base/reference-neutral-chart-response-new-a"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_reference_neutral_chart_response.py $base "$base/openstill-look-intake-source" "$base/reference-neutral-chart-response-new-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_reference_neutral_chart_response.py "$base/reference-neutral-chart-response-new-a" "$base/reference-neutral-chart-response-new-b" "$base/reference-neutral-chart-response-new-audit.json"
~~~

# 限制参考色块复用，仍无法迁移到位的暖色和 Film B

把参考图和目标分成等数量的块，比较普通最近邻和限制参考块只能使用一次的匹配，再用原尺寸局部颜色渲染出片。候选把参考块最大复用次数从 16 降到 1。六个无人浅墙负例均过线，但最近邻和等支持对照同样过线。三种方法对负例都返回了目标原图，暖墙、暖肤和 Film B 仍无完整通过。结束此固定匹配及颜色拟合组合。[事前协议与 EGM 补充](../../experimental/adaptive-reference-20261113/partial-semantic-color-protocol.md) · [数值及版本身份](2026-11-29-partial-semantic-color-evidence.json)

## 比较什么

旧实验已测到同一材质在换灯下用 DINOv2 匹配比 RGB 稳定，但最近邻和双向排名均不够可靠。本轮改的是不同目标块争用同一参考块时的分配约束。限量法可以换用次近的参考，也可在没有合格选择时弃配。两臂都读取普通目标和参考，使用冻结的 DINOv2 特征、相同的 336×336 方形预缩图、相同的色彩均值、0.65 支持线和 80% 强度。约束使用的是同一套视觉特征，未引入新的光照或编辑历史依据。现有低分辨率导向颜色场负责输出，不重新生成目标结构。平均置信度低于 0.1 时，原渲染器直接返回输入。[旧双向排名](2026-11-21-mls-material-bidirectional.md) · [相关渲染与回退](../../experimental/adaptive-reference-20261113/dense_anchors.py)

第三臂和限量法使用完全相同的目标位置、弃配与逐块置信度，但读取最近邻给出的参考颜色，以便检查换掉色块的额外贡献。13 号使用上轮正常工作台的冻结出片，这三个实验臂直接生成原尺寸 RGB8 PNG。预测及哈希写完后才使用同一评分器读取测区和目标答案。未将直接渲染视为工作台兼容性验收。[四套统一评分及原 13 号身份](2026-11-29-warmth-development-workbench.md)

## 画面结果

| 固定组合 | 13 号 | 最近邻 | 限量分配 | 同位置同置信度对照 |
| --- | ---: | ---: | ---: | ---: |
| 无人物浅墙保持 | 0／6 | 6／6 | 6／6 | 6／6 |
| 有意暖墙 | 0／2 | 0／2 | 0／2 | 0／2 |
| 有意暖肤 | 0／6 | 0／6 | 0／6 | 0／6 |
| 整图 Film B | 0／6 | 0／6 | 0／6 | 0／6 |
| 同图逐像素保持 | 8／8 | 8／8 | 8／8 | 8／8 |

无人浅墙的 24 张状态图在三臂都原样返回。MIT 客厅四个参考状态也全部回退，两档底色误差从 13 号的 12.83 和 15.68 RGB8 降到零，实际暖色同步降到零。Beyond RGB 两档未回退，限量法的底色误差降到 9.73 和 8.46，仍超过 3，两档暖色幅度仅为 2.29% 和 0.27%。这一组说明回退能避开无关迁移，也可能拦下希望保留的局部暖色。[MIT 客厅对照](../../outputs/adaptive-reference-20261113/partial-semantic-color-b/comparison/wall/mit/comparison.png) · [Beyond RGB 对照](../../outputs/adaptive-reference-20261113/partial-semantic-color-b/comparison/wall/beyond_rgb/comparison.png)

全部 52 张未回退状态图在保持相同支持与置信度时仍产生了不同成片。每张有 205–307 个被匹配位置改用不同 RGB 的参考块。换色块的影响确实可测，但没有使任何完整方向比等支持对照多通过。限量法相对 13 号失去 1 项暖肤分项和 19 项 Film B 分项。以第 1 位人像从第 2 位取 Film B 为例，限量法整图冷灯响应为 63.05%，高于 13 号的 44.71%。暖灯则从 73.49% 降至 62.04%。两档均未到 75% 下限，底色误差及换灯差也未同时达标。单一灯档改善无法覆盖另一档退化。[Film B 对照](../../outputs/adaptive-reference-20261113/partial-semantic-color-b/comparison/film/01-from-02/comparison.png) · [暖肤对照](../../outputs/adaptive-reference-20261113/partial-semantic-color-b/comparison/skin/2-from-3/comparison.png)

保留「人物参考与无人物目标缺少可对应区域」作为后续判断适用范围的线索。继续用它做保色门控前，需要有独立信号识别 MIT 这类构图不同但应该继承的暖色。接续应优先验证能区别现场照明和有意编辑的新信息。容量限制不能单独提供这项判断。这轮未训练、改动软件或开展独立图像、真人与视频验收。

## 复现与验证

两遍约 82 秒和 85 秒。每遍 240 张新跨图成片、24 张新同图、88 张冻结 13 号输出、20 张图板和 2 份结果 JSON，共 374 文件逐字节一致。审计复跑在评分前逐一核验 352 张 PNG，核对同匹配支持下的置信度、实际换块与原图回退。已有渲染、联合评分与本次匹配共 15 项单元测试通过。最大目标为 1500×1000，审计进程的 CUDA 张量峰值为 225,590,784 字节。该读数不含驱动、其他进程和完整视频处理。

从仓库根复用已有本机视觉环境、DINOv2 固定权重和上轮出片目录。输出目录须不存在。完整照片及权重留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl"
$env:OPENBLAS_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:USE_TF = '0'
& ./.tools/vision-advisor-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_partial_semantic_color.py $base "$base/partial-semantic-color-new"
~~~

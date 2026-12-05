# 直方图类比模型完成两个人像，首遍用尽预算

以 Lee 等人发布的两组权重运行全图直方图类比。保留原片构图的两张成片通过结构检查，但两张都没有同时通过肤色、浅色和风格幅度。原计划六个方向，每遍上限 180 秒。第一遍执行到第三个案例前触发时间上限，四个 REPID 方向缺测，反序运行未开始。 [项目与作者论文](https://junyonglee.me/projects/CTHA/) · [事前协议](../../experimental/adaptive-reference-20261113/histogram-analogy-preflight-protocol.md) · [本机两组成片](../../outputs/adaptive-reference-20261113/histogram-analogy-20261206-a/compare.png)

| 开发例 | 13 号 → Lee 脸部误差 | 13 号 → Lee 浅色误差 | 13 号 → Lee 脸部风格幅度 |
| --- | ---: | ---: | ---: |
| 湖边人像 | 61.27 → 55.88 | 15.34 → 13.19 | −6.6% → 1.8% |
| 森林人像 | 5.26 → 23.86 | 18.60 → 27.96 | 104.2% → 211.5% |

误差以 RGB8 平均绝对差计。湖边整图误差从 16.08 降到 12.40，脸部参考效果几乎没有传过去，前景仍偏红。森林人像的脸部过度变化，浅色也明显偏离预期。结构梯度相似度分别为 0.989、0.932。另有两张目标自身作参考的输出，整图仍然改变 10.20 和 10.62 RGB8。两份同图结果是作者模型的实际成片，未加上产品可以采用的同图旁路。两组已有严重颜色问题且消耗超出预算，停止扩跑这个全图方案。

## 模型身份和尺寸核查

官方作者 ZIP 的分段长度核验合计 152,614,893 字节，两件取出的权重通过 ZIP CRC，并与 ColorTransferLib 公布的两件 SHA-256 相同。作者源码固定在 `680165a7c7d7c231896b963917c7ed32b8f10dea`，下载的 34 个源码和配置文件逐件核对 Git blob。源代码为 AGPL-3.0，本次只用做隔离的本机对照。取件清单预估少算了几个文件，识别后以固定 Git 树核验。首次启动因参数名不一致在推理前退出，修正入口后使用同一权重。 [作者源码与权重入口](https://github.com/codeslake/Color_Transfer_Histogram_Analogy/tree/680165a7c7d7c231896b963917c7ed32b8f10dea) · [公开权重哈希索引](https://huggingface.co/hpotechius/ColorTransferLibModels/tree/main/Lee20)

推理用 PyTorch 的仅权重读取并严格载入两个网络。按作者 Lab 编码与全图模式运行，未使用语义替换。跳过不用的绘图和旧 Torch7 导入。作者回裁代码额外截去右侧和底部各 30 像素，两张原生裁切均为 495 × 670。通过网络输出回调截取补边后有效的 525 × 700 区域，对两种裁切的重叠部分复核到完全相同的 RGB8 像素。将完整裁切缩放到原图尺寸，再按同一 80% 强度与原片混合。适配保留作者网络与输入颜色编码。 [适配入口](../../experimental/adaptive-reference-20261113/probe_histogram_analogy_author.py)

本机处理时记录过显存仅余 60 MiB。此为运行中的一次观测，180 秒的停止由对照脚本的实际计时触发。已保存的两组图另行评分，独立从 PNG 复算 18 项区域分数、对照裁切、强度和同图偏差，既有评分工作台 4 项回归通过。已完成的两份不算独立样例，也未作为整体六组或软件升级的成绩。 [数值和文件身份](2026-12-06-histogram-analogy-author-evidence.json)

## 本机复查

复用[已有评分路径](2026-12-06-dgpst-self-calibrated-color.md#执行时间与复现)，改用视觉研究解释器并在现有 `PYTHONPATH` 后加入 `$b/metadc-inr-upstream-f9692d7/site`，复用已核验的 scikit-image 0.25.2。已有作者文件、来源清单与权重均保存在本机 `$b/histogram-analogy-author-20261206`。以下命令以原预算复现，不要求等待六份结果。如果触发预设超时，先检查实际生成的图，不启动反序。

~~~powershell
$env:PYTHONPATH += ";$b/metadc-inr-upstream-f9692d7/site"
$env:CUBLAS_WORKSPACE_CONFIG = ':4096:8'
$env:USE_TF = '0'
& '.tools/vision-advisor-env/Scripts/python.exe' -X utf8 "$r/probe_histogram_analogy_author.py" $b "$b/histogram-analogy-author-20261206" "$b/histogram-analogy-recheck"
~~~

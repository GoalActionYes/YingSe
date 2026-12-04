# 逐对优化的 ColorFM-O 本机对照仍会搬入场景颜色

用同一目标和一张普通参考分别拟合各自的颜色流，12 张成片覆盖六个真实作者方向的未编辑、已编辑参考。ColorFM-O 加本机 SegFormer B0 的变体完整通过 **0／6**。本轮计入 21 项原分项失守或重点区域误差增加，13 号与其减半对照也都为 0／6。少量人像区域更接近目标风格，白墙及暗场有明显退化。结束这一固定方案。 [事前协议](../../experimental/adaptive-reference-20261113/colorfm-o-local-protocol.md) · [本机成片图板](../../outputs/adaptive-reference-20261113/colorfm-o-local-20261205-a/compare.png) · [逐区读数](2026-12-05-colorfm-o-local-evidence.json)

## 实际出片

| 目标、参考状态和区域 | 13 号 | 13 号减半 | ColorFM-O 本机 B0 |
| --- | ---: | ---: | ---: |
| 白砖墙，未编辑参考，墙面 | 51.27 | 25.50 | 84.00 |
| 暗场，未编辑参考，脸颊 | 19.42 | 9.83 | 92.40 |
| REPID 1831，已编辑参考，脸部 | 8.54 | 12.27 | 31.16 |
| Gold 200 室内，已编辑参考，右脸颊 | 15.80 | 20.44 | 7.82 |
| Gold 200 室内，未编辑参考，右脸颊 | 1.96 | 1.03 | 4.06 |
| Gold 200 室外，已编辑参考，浅色区 | 10.75 | 14.36 | 5.61 |

数值为 RGB8 MAE，使用相同原尺寸、80% 强度和区域。未编辑状态比目标原片，已编辑状态比真实作者成片强度合成后的预期。Gold 200 室外浅色区的风格响应由预期的 24% 升至 110%，绝对误差仍为 5.61，超过 3。白墙原片为偏冷浅色，未编辑暗场参考已经把墙明显压暗。暗场反向接收白墙场景时人物过亮。分割类别用于选拟合色对，最终仍按一份全局 RGB 映射出片。因此此对照既测外部配色估计，也保留了已知的渲染空间限制。 [原 ColorFM-L 对照](2026-11-18-colorfm-l-screen.md) · [作者颜色对实现](https://github.com/cszn/ColorFM/blob/64c84c228cb505425c18546b886d3c80906f5e27/datasets/color_pairs.py) · [作者积分实现](https://github.com/cszn/ColorFM/blob/64c84c228cb505425c18546b886d3c80906f5e27/solvers/colorfm_o_solver.py)

## 实际使用的范围

只补齐固定源码的两个小文件，共 9,121 字节，其他上游文件用已在本机核验的副本。实际配色使用作者原数据集类和 MLP，拟合和五步积分用本机 PyTorch，B0 代替作者默认 B5。未安装 Lightning 或 flow-matching、未取得 B5 权重。各目标都重新拟合 700 步。全部 12 次最后一批拟合损失均低于第一批，另用合成已知 RGB 改色检验独立样本，误差 0.3863 RGB8。拟合与真照片风格判断是两个不同的检查。此处结果不外推至作者默认 B5 或完整发布流程。 [ColorFM 上游](https://github.com/cszn/ColorFM/tree/64c84c228cb505425c18546b886d3c80906f5e27) · [本机所用 B0 权重条款](https://huggingface.co/nvidia/segformer-b0-finetuned-ade-512-512)

继续投入前，应在实际的未编辑和有意调色对照里给出分离场景色的证据。单纯换分割尺寸、增加迭代或让整幅图更接近参考分布，不作为本固定方案的续跑依据。此轮为开发比较，未进入软件、独立自然评价或视频性能验收。

## 复核和运行

同一 RTX 4060 Laptop GPU 两遍总用时 41.53、42.72 秒，包含六组输入读取、模型推理取颜色对、十二次拟合、渲染、保存和评分，Python 启动与库导入另计。15 个文件逐字节一致。重新读取实际 PNG 核查 52 项限定区域像素误差，六个同图保持，四项既有工作台测试通过。全部图片、权重和外部源码留本机。

采用[已固定的配对开发环境](2026-12-05-log-affine-colour-replay.md#复现与复核)，改用本机 CUDA 视觉环境。上游文件的 Git blob、分割文件和源码哈希在脚本中固定。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/vision-advisor-env/Scripts/python.exe'
$env:CUBLAS_WORKSPACE_CONFIG = ':4096:8'
$env:HF_HUB_OFFLINE = '1'
$u = '.tools/ColorFM-o-source-20261205'
$seg = '.tools/scene-segformer'
& $py "$r/probe_colorfm_o_local.py" $b $u $seg "$b/colorfm-o-local-repro-a"
& $py "$r/probe_colorfm_o_local.py" $b $u $seg "$b/colorfm-o-local-repro-b" --reverse
& $py -m unittest -q test_warmth_development_workbench
~~~

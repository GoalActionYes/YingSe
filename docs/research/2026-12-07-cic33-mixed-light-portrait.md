# 混光人像的作者局部调色进入了映色成片的浅背景

从论文图版区分了三份参考。图 11(e) 为 D65 下另一次实拍，图 13(a) 为混光人像，图 13(c) 为论文作者应用局部肤色调整的结果。图 10 的算法 D65 输出没有用于实拍参照。三份参考只保留共同有原图像素的内部区域，交给同一版映色给另一张真人照片调色。 [原论文图 10、11 和 13](https://doi.org/10.2352/CIC.2025.33.1.5) · [本机参考与成片](../../outputs/adaptive-reference-20261113/cic33-mixed-skin-shared-crop-20261207-a/混光与后期调整对照.png)

| 成片的区域变化 | D65 参考换成混光参考 | 混光参考换成作者局部调色参考 |
| --- | --- | --- |
| 左脸颊 | [26，0，−27] | [−3，0，12] |
| 右脸颊 | [24，−1，−30] | [−2，0，12] |
| 左浅背景 | [21，3，−15] | [−1，0，7] |
| 右浅背景 | [19，−2，−17] | [−1，0，7] |

数字为固定测区的 RGB8 差分中位数，列出红、绿、蓝三个通道。改用混光参考以后，脸颊和浅背景均变暖。改用作者局部调色参考以后，脸颊向较冷方向变化，目标浅背景也发生同向变化。需要同时核对所需风格有没有传到人物，以及人物的局部变化是否进入背景。D65 对照包含不同裁切和显影不确定性，成片差不能全部归因于只改变灯色。 [事前协议与无填充裁切修正](../../experimental/adaptive-reference-20261113/cic33-mixed-light-portrait-protocol.md) · [逐区值和回执](2026-12-07-cic33-mixed-light-portrait-evidence.json)

## 图版是否可作实拍基准

图 13 原像与后期版的全脸梯度相似度为 0.880，左右颊为 0.821、0.872，低于 0.90 要求。D65 实拍图版和混光图版的两颊为 0.482、0.172。以对应测区中位数比较，作者编辑与混光至 D65 的双颊变化幅度比分别为 0.303、0.231，均低于旧准入线 0.75。整个样本仍作为开发对照，不适合作为逐像素相机颜色真值或训练对。

首次检查图板时发现归一化参考里含有镜像填充。原结果保留作预处理失败记录。改用所有图版均能逐像素证明有来源图像的内部范围后，重新导出并核对颜色。修正上述边缘后，浅背景受影响的结论仍成立。论文的相机设置来自其均匀灯实验说明；此混光样例没有逐张 RAW 和曝光记录，论文的人评也不计入映色的人评。 [图像、捕捉及评估方法](https://library.imaging.org/admin/apis/public/api/ist/website/downloadArticle/cic/33/1/5)

## 实际出片与复验

冻结独立课程候选 c50a7a8，对同一目标和三份参考走正常的上传、分析、80% PNG 导出，微调保持默认。同图旁路逐像素保持目标。对修正后的共同区域正反跑两遍，11 份对象、裁片和成片逐字节相同，另直接从落盘 PNG 独立复算八项区域向量。未新增训练或改动产品。论文、裁片和全尺寸成片留本机。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$runtime = 'C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1205-1369-0_26.1205.1369.0_x64__3k8sg7r9htsxt/dependencies/python/Lib/site-packages'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages;$runtime"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
$course = 'C:/Users/HP/.codex/worktrees/course-irregular-alpha/创新联合大作业'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_cic33_mixed_light_portrait.py" "$b/cic33-mixed-skin-intake-20261207" "$b/jianying-native-cross-scene-20261207/target-original.png" $course "$b/cic33-mixed-skin-shared-crop-repro" --reverse
~~~

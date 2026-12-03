# 固定曝光和白平衡的人像仍需核查脸部位置

MUCT 说明其正面人像以固定曝光、白平衡和相机设置拍摄，在办公室照明基础上搭配卤素灯。本轮读取正面 a 相机的 15 张公开 RGB JPEG，涉及 6 位无眼镜参与者，沿用正式发布的人工标注。相机论文写的传感器尺寸为 640 × 480，发布的人像 JPEG 是 480 × 640。独立检验脸部位置后，**24 个换灯方向中没有一个适合逐像素比对脸颊**。 [事前协议](../../experimental/adaptive-reference-20261113/muct-fixed-camera-protocol.md) · [发布论文](https://milbo.org/muct/) · [标注定义](https://milbo.org/muct/muct-landmarks.html)

两组方向在鼻部和嘴角的最大残差仅为 2.18 和 2.19 像素，达到了 2.5 像素要求，但两处脸颊梯度都没达到原位门槛。另两个方向各有一处脸颊梯度通过，留出的最大残差为 3.89 和 3.98 像素。15 次同图控制的两处脸颊全部通过。不能将仅满足其中一项的情况当作局部对齐，也不能据此判断灯色与后期冷暖是否接近。 [数值与哈希](2026-12-03-muct-fixed-camera-evidence.json)

本轮没有对 MUCT 做冷暖成片，也没有启动训练。固定相机进一步收窄了来源要求，仍须确保换灯前后局部结构可比。后续优先使用带相机参数的短连续拍摄和可验证的相邻帧。背景固定的录像可帮助筛查浅色墙面；相机参数或人脸位置证据不足时，应用范围分别停在视频回归或背景测量。

## 同镜头的开灯对照

另从 LASIESTA 发布者取得连续拍摄的 I_IL_01 原始帧和背景标注。作者记录是室内开灯。全 300 帧按两帧都标成背景的位置计算相邻亮度差，第 129 帧的最大中位变化为 12.15 RGB8，次高为 4.00。以第 129 帧为中心取前后各 8–12 帧，只从第 119 帧登记门上白纸、浅墙、右白条及两个固定标志。标注只参与把行人移出测区。 [LASIESTA 说明与 CC BY-SA 4.0](https://samba.gti.ssr.upm.es/data/lasiesta_database) · [作者论文](https://doi.org/10.1016/j.cviu.2016.08.005)

第 119 到第 139 帧，门上白纸的中位 RGB 变化为 (+38, +37, +37)，浅墙为 (+27, +27, +27)，右白条为 (+36, +36, +36.5)。其余四对也以变亮为主，测区有效范围为 88.6%–100%。门把手附近的五次配准都通过，墙上开关附近的零位相关只有 0.149–0.378，低于原有 0.60 门槛。没有查到该片手动曝光和白平衡设置。这段片可保留作真实开灯的视频回归，当前用途止于记录开灯后的亮度响应和局部配准。 [连续帧数值与哈希](2026-12-03-lasiesta-switch-evidence.json)

用证据中的帧号和半开矩形重算。每对帧将两张标注均为黑色且两帧三通道均在 16–239 的像素保留，逐通道求相对前帧的差值中位数。门把手、墙面开关及整图用现有 `warm_capture_preflight.registration`。改变读帧顺序后数值一致。来源帧留本机。

## MUCT 复验

按证据中的 Git 提交下载作者的正面图及标注归档，分别保存为 `muct-a-jpg-v1.tar.gz.full` 和 `muct-landmarks-v1.tar.gz.full`。脚本会校验两个归档哈希。按正序和倒序各运行一次，报告 SHA-256 均为 `4c04fc12135eeca8211c277effd28e26bcb0baaf7def49dd9e3a6efce83391af`。原片和标注留本机。 [固定 Git 版本及使用说明](https://github.com/StephenMilborrow/muct/tree/31ff0acb7fa77f316f8e490e6e299b889aa36bd0) · [原始说明](https://github.com/StephenMilborrow/muct/blob/31ff0acb7fa77f316f8e490e6e299b889aa36bd0/README.txt)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$stage = "$base/capture-fixed-camera-20261203"
& .tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_muct_fixed_camera.py $stage "$stage/recheck"
~~~

# 同一 S24 RAW 的相机白平衡和人工偏好能否在普通参考中区分

前一轮把同一 Raw 的相机和人工偏好白平衡放入同一显影，发现 0004 的成片很接近，但对应目标变化也很弱。本轮用同一公开来源检验更严格的问题。两种参考外观足够接近时，保持目标颜色和施加已知偏好是否会要求显著不同的成片？如果会，可定量检验普通两图推理面对近似参考时的稳定性。 [前一批已知偏好试验](2026-12-07-s24-preference-wb.md) · [发布方的中性及人工偏好定义](https://github.com/SamsungLabs/time-aware-awb/blob/55d193db82fe0d92738a22833657c3cfa58468ab/s24-raw-srgb-dataset/README.md)

固定衍生版训练段前 128 个已有编号的标注。本机只下载 552,350 字节元数据。用公布的相机矩阵和统一绿色增益定义计算线性灰色的最大通道增益，先要求人工偏好与中性状态相差至少 12%，相机与人工偏好最多相差 2.5%。按相机和人工偏好距离从小到大固定两张，不依据实际像素或评分换样。2026-12-07 的选中编号为 0108、0040。两张 RAW 合计 33,436,605 字节，保留原许可的非商业研究范围。普通独立验收集继续封存。

两张 RAW 各用同一拍摄像素、色彩矩阵、曝光和 sRGB 曲线重建相机、中性和偏好白平衡，两份参考共用相同 90° 旋转。从相机和偏好两份合成图的每通道整数中点产生共同输入。只有每像素三通道都与两个端点相差至多 2 RGB8，才可称该固定素材在这个公差下允许同一输入。若有超线像素，分别报告全图比例和最大值，保留失败。共同输入是有界的构造对照，未代替作者直接发布的相机成片。

固定已有课程候选 `ac6469f` 和 S24 上一轮真人目标，80% 强度、默认手动设置。用相机态、偏好态和共同参考走实际两图分析及 PNG 导出。已知相机态的目标约定为保持原片，有意暖调的目标用论文发布的中性到偏好白平衡变化线性变换后重放到同一目标。这里的两个任务约定只用于离线分析。各区沿用原来的 3 RGB8 误差线。若某区域两个期望的 MAE 超过 6，那么使用同一输入的任何成片至少一侧会超 3。像素公差和目标分歧同时达到才计为本轮有效区分限制。另保留相机与偏好分别输入时真实成片差异，无附加调色前历史供软件读入。

同图保持继续核对。CPU 单遍预算 2 分钟，无安装或训练。两个来源顺序对调复跑，对落盘 PNG 重算结果。结果只用于判断是否需要更多参考端信息，普通单参考的整体画质标准保持原要求。


## 结果

两张入选样片均存在满足每通道两码值公差的共同参考。日光样片 0108 更严格。相机版和偏好版的任一通道差至多 1 RGB8，整图平均差 0.250 RGB8。夜景样片 0040 的最大通道差为 3，整图平均差 0.198 RGB8。接近来自相同 RAW 的相机与偏好增益，不涉及用原图后期拟合或挑换选中的照片。 [原始参考与共同输入](../../outputs/adaptive-reference-20261113/s24-wb-ambiguity-20261207/forward/references.png)

| 参考样片 | 左颊两个目标结果的差 | 右颊差 | 左浅背景差 | 右浅背景差 |
| --- | ---: | ---: | ---: | ---: |
| 0108 日光 | 4.86 | 5.23 | 7.33 | 7.62 |
| 0040 夜景 | 3.94 | 4.25 | 5.80 | 5.98 |

单位均为 RGB8 区域平均绝对差。0108 的左右浅背景在共同输入下，任意同一成片的两任务误差之和至少分别为 7.33、7.62。因此左右区的较差一项目标至少会差 3.67、3.81 RGB8。0040 的四区和 0108 的两颊没有越过这项判定线。这个范围只适用于已声明的共同参考公差、目标差异和本机开发输入。相机估计和人工偏好来自实际采集标注，两种任务由本轮明示，未推断实际用户心中的唯一意图。 [共同输入实际成片与两种期望](../../outputs/adaptive-reference-20261113/s24-wb-ambiguity-20261207/forward/targets.png)

现有映色在 0108 共同参考的右浅背景，对保持和偏好两种期望的误差分别为 32.18、31.22 RGB8，远高于此案例的 3.81 下界。即使直接输入 0108 相机版或偏好版，右浅背景的成片变化也只有 0.115 RGB8。后续需要同时做两件事。可辨的情况下减少保色与偏好之间的真实成片误差，外观近似时使用另外可核验的线索。两个场景仍为开发诊断，本轮没有替换软件或改变单参考验收门槛。 [机器回执](2026-12-07-s24-near-identical-wb-evidence.json)

## 复现

从固定衍生版数据树的 `train/data` 获取 `img_0000.json` 至 `img_0127.json`。每条在发布的颜色矩阵下比较中性到偏好、偏好到相机对白色 [1,1,1] 的最大绝对通道变化。按相机偏好距离升序、偏好变化降序固定头两张。保留元数据收件的 SHA-256 和排名在本机 `metadata-screen.json`，RAW 的 LFS 文件身份在脚本中固定。两次成片分别用时 11.98 和 11.73 秒，19 张图和报告逐字节一致。独立复核 128 份元数据、两张共同输入的公差和八项区域下界。 [公开的固定衍生版](https://huggingface.co/datasets/Lukhausen/S24-Raw-sRGB-2k/tree/c233b3ab441d24b8fd57c33b0ab99a205fc8b84b)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$runtime = 'C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1205-1369-0_26.1205.1369.0_x64__3k8sg7r9htsxt/dependencies/python/Lib/site-packages'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages;$runtime"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
$course = 'C:/Users/HP/.codex/worktrees/course-linear-aligned-fallback/创新联合大作业'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_s24_near_identical_wb.py" $b $course "$b/s24-wb-ambiguity-20261207/replay" --reverse
~~~

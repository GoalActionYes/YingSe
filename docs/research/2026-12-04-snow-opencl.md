# GPU 显影分离了作者雪景的加暖操作

同一份原片和作者侧车使用原版 Windows darktable 5.4.1，改用 OpenCL 后取得实际成片。单独开启作者新增的 RGB 色彩平衡，使前景雪变化 **12.29 RGB8**，超过原 3 RGB8 保护线。用此开关作为普通双图参考，13 号在另一张目标里仍明显改变白墙和人像白幕。保留这组可复现的真实后期操作及其跨场景输出，供现有画质回归使用。 [事前协议](2026-12-04-snow-opencl-protocol.md) · [完整数值](2026-12-04-snow-opencl-evidence.json)

## 恢复了什么

此前用同一二进制、原片与作者记录，CPU 路径在得到像素前以 0xC0000005 退出。此次开启 OpenCL，沿用原输出尺寸、sRGB、RGB8 及自定义预设关闭设置。每遍三份显影的导出日志都确认使用 RTX 4060 Laptop GPU 对 4608 × 3456 数据去马赛克。得到作者技术白平衡、带原始完整历史的加暖以及只关新增色轮的三种 1440 × 1080 成片。暖版与关态侧车相差一字节，两次导出的三张 PNG 与对照图逐件相同。技术白平衡和暖版相对发布 JPEG 的梯度相关分别为 0.99730 和 0.99749，平均绝对误差为 3.14 和 2.06 RGB8，技术白平衡版超过原 3 RGB8 线。旧 CPU 崩溃的具体故障仍未定位。 [既往缺失的显影和素材来源](2026-11-30-playraw-snow-authored-warmth.md) · [实际开关图](../../outputs/adaptive-reference-20261113/playraw-snow-opencl-verified-a/comparison.png)

单开色轮的整图变化为 16.98 RGB8，红减蓝变化的中位数为 +40。前景雪的红减蓝变化为 +31，受光岩石为 +40。作者技术白平衡重放与只关闭色轮的画面整图差为 2.13 RGB8，前景雪差为 1.38 RGB8。1,351,639 个关态内部像素里新增通道端点 1,062 个，约 0.079%，低于 2% 的检查线。雪保护未通过，此操作保留作同时变暖和改变近中性色的反例，暂不作为项目训练样例。

## 同一开关对普通两张输入的影响

固定既有 MIT 室内目标和 Gros 人像。每次只给 13 号原始目标和一张雪景参考，强度 80%。表中数值用 RGB8 平均绝对误差表示。两份成片的变化用来测量参考开关的实际影响。两张目标均无作者同款成片，本次无目标审美答案。

| 目标测区 | 关闭色轮参考相对原图 | 开启色轮参考相对原图 | 两张成片差 | 固定减半后的两张成片差 |
| --- | ---: | ---: | ---: | ---: |
| MIT 左墙 | 16.47 | 9.88 | 9.34 | 4.63 |
| Gros 右白幕 | 36.56 | 35.87 | 9.79 | 4.90 |
| Gros 右脸颊 | 12.26 | 8.45 | 5.75 | 2.88 |

额外的色轮让实拍目标两处被选的近中性色以及脸颊都往暖色移动。白幕在色轮关态时已与目标原图相差 36.56 RGB8，减半仍差 18.08。雪景关态保留原有的白平衡等编辑，因此需要同时保留参考基础显影的影响和明确作者调整造成的增量。新出片只说明开关可观察和当前软件对此敏感。原始目标的画质升级仍待通过门槛。 [本机 MIT 成片](../../outputs/adaptive-reference-20261113/playraw-snow-opencl-workbench-a/mit-comparison.png) · [本机 Gros 成片](../../outputs/adaptive-reference-20261113/playraw-snow-opencl-workbench-a/gros-comparison.png)

## 验证与复现

GPU 两遍用时 73.78 和 23.02 秒，首遍含新缓存的内核编译。工作台两遍用时 10.76 和 10.61 秒。14 张文件含四张正常成片、两个同图导出、四张减半、一对目标输入及两张对照图，逐文件一致，两份回执一致。同图逐像素保持。旧发布 JPEG 工作台入口复跑的 16 张 PNG 及逐区域读数均与旧归档一致，已有 4 项工作台单元测试通过。照片、侧车、权重和完整成片均留本机。未训练或调整软件默认调色。

使用 [原雪景发布对照](2026-11-30-playraw-snow-authored-warmth.md#复现与证据) 的归档和研究依赖。从仓库根目录映射空闲 ASCII 盘符，例如 V 盘，使用本机归档的 darktable 5.4.1。两个方向使用不同的新输出目录。原有脚本默认仍可执行原来的路径。

~~~powershell
$base = 'V:/outputs/adaptive-reference-20261113'
$python = 'V:/.tools/adaptive-env/Scripts/python.exe'
$driver = 'V:/experimental/adaptive-reference-20261113'
$source = "$base/playraw-snow-authored-warmth-source"
$cli = "$base/playraw-sky-toggle-v1/runtime-5.4.1/bin/darktable-cli.exe"
$env:NO_PROXY = '127.0.0.1,localhost'
& $python "$driver/probe_playraw_snow_authored_warmth.py" $source $cli "$base/playraw-snow-opencl-new-a" --opencl
& $python "$driver/probe_playraw_snow_authored_warmth.py" $source $cli "$base/playraw-snow-opencl-new-b" --opencl --reverse
& $python "$driver/probe_playraw_snow_authored_endpoints.py" $base $source "$base/playraw-snow-opencl-workbench-new" --isolated "$base/playraw-snow-opencl-new-a"
~~~

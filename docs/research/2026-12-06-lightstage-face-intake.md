# 同一真人的换灯与数字暖调小样

旧人像换灯对照混入了姿势与表情变化。这里从 Paul Debevec 团队发布的 Light Stage 2 演示取两份最低分辨率反射图，在固定像素位置重建两种方向相反的彩色照明，并与数字调色比较。两位人像都出现全脸颜色相近、画面左右脸部仍偏向不同颜色的情况。该组合可用于检验普通参考调色是否把参考自身的受光误当成要迁移的风格。 [发布者与下载说明](https://www.pauldebevec.com/FaceDemo/) · [采集方法](https://cseweb.ucsd.edu/~viscomp/classes/cse274/fa22/readings/p145-debevec.pdf) · [事前协议](../../experimental/adaptive-reference-20261113/lightstage-face-intake-protocol.md)

| 公开小样档 | 档位 | 画面左半脸部测区 R−B 残差 | 画面右半脸部测区 R−B 残差 |
| --- | --- | ---: | ---: |
| Emily，96 × 144 | A | +4.02 | −3.52 |
| Emily，96 × 144 | B | −3.77 | +3.16 |
| Paul，72 × 108 | A | +6.32 | −5.39 |
| Paul，72 × 108 | B | −6.08 | +4.96 |

每一格为换灯重建相对于对应数字调色的平均红蓝差，按 RGB8 码值读数。数字调色在共同白光基底上乘全图三通道系数，使脸部测区的线性 RGB 平均值与该次换灯重建相同。两者各半脸的 RGB8 平均绝对差为 1.53–2.59，红蓝残差呈反向。选取脸部矩形内亮度足够的像素，四个半区含 598–928 像素。所有状态用共同曝光尺度和 sRGB 编码。图板从左到右为白光、重建 A、数字 A、重建 B、数字 B。 [本机十张成片](../../outputs/adaptive-reference-20261113/lightstage-face-development-20261206-a4/compare.png)

## 文件身份与复现

只获取两个 ZIP 尾部目录和最低档压缩成员，合计下载约 2.25 MB（含 57,350 字节的参考源码 ZIP）。最低档为 32 × 16 个照明方向的压缩反射图。两个断言检查了局部成员名和 ZIP 目录 CRC，另检查尺寸、通道平面和压缩串边界。第一次按像素交错解释读取顺序时，出图显示重复人脸，按发布者的红、绿、蓝三个平面改正后才评分。没有运行原演示程序。像素来自真实人脸反射场的重建，两种彩色照明和全图数字增益为本轮构造条件。这些低分辨率结果用于因果开发对照，和实体多档灯的真实拍摄、作者成片与独立自然评价各有用途。发布页未列再分发许可，原件和生成结果保留本机。

两遍分别 2.19 秒和 2.09 秒。10 张渲染、图板和 JSON 逐字节一致。另从落盘像素复算 16 项区域读数，核对常量照明只产生直流系数及正反照明在主体区域的线性中点。研究分支保留读取工具和数值。下一步用同一目标分别接四种参考，冻结 13 号，比较换灯负例下的误染和预期数字风格的迁移。若一类只靠全图统计相近，检查局部同材质读数能否在两位之间对换验证。只有开发成片通过后才考虑进一步素材。 [全部读数及哈希](2026-12-06-lightstage-face-intake-evidence.json)

从仓库根目录执行。两个 ZIP 的尾部和最低档成员都通过 HTTP Range 单独取得。脚本读取本地件，文件名如下。

| 文件名 | 发布地址 | 字节范围 |
| --- | --- | --- |
| `paul.zip-tail` | [Paul ZIP](https://www.pauldebevec.com/FaceDemo/face-paul.zip) | `-65557` |
| `paul.member` | [Paul ZIP](https://www.pauldebevec.com/FaceDemo/face-paul.zip) | `55613-988852` |
| `emily.zip-tail` | [Emily ZIP](https://pauldebevec.com/FaceDemo/face-emily.zip) | `-65557` |
| `emily.member` | [Emily ZIP](https://pauldebevec.com/FaceDemo/face-emily.zip) | `64769-1191180` |

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
$source = "$b/lightstage-face-intake-20261206"
$env:OPENBLAS_NUM_THREADS = '2'
& $py -X utf8 "$r/probe_lightstage_face_intake.py" $source "$b/lightstage-face-repro-a"
& $py -X utf8 "$r/probe_lightstage_face_intake.py" $source "$b/lightstage-face-repro-b" --reverse
~~~

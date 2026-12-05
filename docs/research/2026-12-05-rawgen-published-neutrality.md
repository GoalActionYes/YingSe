# RawGen 公开结果中，五种调色稿更接近同一拍摄底色

在作者的五块完整图板上，分别核对五位调色者的输入、CIE XYZ Net、RawGen 和拍摄底色展示。排除叠加文字和热图并校正排版后，五组的 RawGen 结果都比 CIE XYZ Net 更接近拍摄底色，各编辑版本之间的差距也更小。中心测区独立计分得出相同方向。结果支持继续验证「先估计拍摄底色，再读出相对编辑」能否用于映色。 [事前方案及排版补记](../../experimental/adaptive-reference-20261113/rawgen-published-neutrality-protocol.md) · [原作者图板](https://dy112.github.io/rawgen-page/#comparison) · [作者论文的同图五款实验](https://arxiv.org/html/2604.00093v1#S4.SS2)

| 作者示例 | 到拍摄底色的平均差，CIE XYZ Net → RawGen | 五个输出之间的差，CIE XYZ Net → RawGen |
| --- | ---: | ---: |
| 1，浅色犬与路面 | 45.62 → 3.60 | 15.15 → 3.73 |
| 2，玫瑰 | 18.12 → 5.43 | 12.79 → 6.32 |
| 3，白色温度表 | 30.41 → 6.86 | 22.38 → 8.58 |
| 4，花枝 | 15.70 → 7.43 | 9.96 → 5.00 |
| 5，室内屋顶 | 24.06 → 5.64 | 14.18 → 6.48 |
| 每个内容组等权 | 26.78 → 5.79 | 14.89 → 6.02 |

数字为图板中的 RGB8 平均绝对差。右列按每组五份输出组成的十对比较计算。中心区等权平均从 30.34 降到 7.17，输出间差从 16.39 降到 7.60。画廊是作者选出的缩图展示，像素经过排版及 WebP 编码。测量不能转成工作 XYZ 误差，也没有真人肤色和跨场景作者成片。在出版样本上，结果只支持这种估计降低了同一画面受原调色影响的程度，尚不能证明估计误差足够小，或能让映色自动识别实际换灯和有意加暖。

透明边直切时，四个图板的重复底色差超过 3 RGB8，第 3 组还遇到相邻透明缝合并。复核发现列之间约有 6 像素排版错位。用同板最底一行的重复底色决定平移，对同一列所有方法施加同样的平移，并继续使用原误差门槛。校正后重复底色对的最大误差为 1.56–2.20 RGB8，最低亮度梯度余弦为 0.874。初次拒绝、原图尺寸、共同测区和两遍结果均有记录。 [图板与校验数值](2026-12-05-rawgen-published-neutrality-evidence.json)

RawGen 主推理依赖已授权的 FLUX.1-Kontext-dev，作者建议至少 40 GB 显存。本机 RTX 4060 Laptop 的总显存为 8,188 MiB。作者主页的图板足以做这项对照。现阶段值得保留的是跨显影的监督方法，以及把「输出看起来一样」和「输出接近拍摄底色」同时测量。后续若能用原尺寸线性数据或更轻的推理获得真实底色估计，仍须在既有同灯编辑、实际换灯、人像与浅墙的出片对照里联合验收。 [发布依赖、权重与适用范围](https://github.com/DY112/RawGen/tree/39f959b4a4b0e8ba256465d53ce4b8a397d997ba#requirements)

## 核验和复现

基于固定提交取得五个 WebP，共 1,361,194 字节。每件检查发布仓库的 Git blob 和大小。正序、反序两个报告逐字节一致。另用单独的掩膜循环和逆向平移公式复算 3 组共 12 个指标，结果一致。原工作台 4 项评分测试通过。没有执行 RawGen 推理或新训练。输入图板和裁片留在本机，未进入封存评估。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$e = 'experimental/adaptive-reference-20261113'
$source = "$b/rawgen-published-neutrality-source-20261205"
$env:PYTHONPATH = ".;$e;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$py = './.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$e/probe_rawgen_published_neutrality.py" $source "$source/check-a.json"
& $py -X utf8 "$e/probe_rawgen_published_neutrality.py" $source "$source/check-b.json" --reverse
Get-FileHash -LiteralPath "$source/check-a.json", "$source/check-b.json"
~~~

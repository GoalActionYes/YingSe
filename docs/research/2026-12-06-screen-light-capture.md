# 连续录制的屏幕补光采集

不同内容的参考图会把现场灯色和后期暖色混在一起。已有公开连续样片证明，相邻帧有机会同时满足两侧脸颊配准和色差条件。那些样片没有记录固定的相机曝光和白平衡。这个离线页面让一次录像内依次得到 A 中性光、B 暖光、A2 中性光复拍，供既有预检判断脸颊与浅色物是否适合下一轮开发。 [打开屏幕补光页](../../experimental/adaptive-reference-20261113/screen-light-capture.html) · [已有连续人像证据](2026-12-03-uw-screen-light-control.md) · [事前协议](../../experimental/adaptive-reference-20261113/screen-light-capture-protocol.md)

## 第一组怎样拍

1. 用固定的手机拍摄。让显示屏在镜头外补光，把脸颊、浅色物和可用于定位的地标留在同一画面。固定手机、屏幕、环境光和人脸朝向。关闭会改变屏幕颜色的自动色温或夜间模式。相机使用固定曝光、白平衡和焦点，维持同一种 SDR 录制或显影设置。
2. 先开始手机录制，再点网页的「开始 15 秒补光」。进入全屏后先显示中性光 3 秒以稳定，后续中性、暖色、复拍中性各持续约 4 秒。观察中途退全屏或失去页面可见状态时的中断提示。结束后可展开运行记录，保存实际切换时间。
3. 在录像里定位可见的两次换色，分别从三个稳定区间内选帧。避开过渡、眨眼、姿态明显移动和条纹。在同一色彩管理设置下导出等尺寸 SDR sRGB PNG，存为 `A.png`、`B.png`、`A2.png`。录像与浏览器计时没有自动同步，用录像里的换色和可见材质定位。 也可用 B 档的录像位置和该次回执[自动提取三帧](2026-12-06-warm-capture-clip.md)。记录光源、屏幕与手机设置，以及照片的用途。
4. 用原预检流程给 A 和 B，并通过 `--repeat-a` 提供 A2。先在 A 的同一坐标系记录脸颊、浅色物及各自附近的定位点，检查另外两帧尚能在该部位逐像素对应。先按原规则指定一个主要测区及保护区，读完整失败原因。通过后再核对另一测区。 [预检运行命令](2026-11-24-warm-capture-preflight.md#拍第一组时怎么用) · [同档复拍检查](2026-12-06-warm-capture-repeat.md)

当前设置的 B 相比 A，计算出来的线性 sRGB 亮度低 0.123%。这是屏幕输入信号的比较。脸颊和浅色物实际收到的光由显示器、环境光和相机响应共同决定。继续沿用两种变化各至少 3 RGB8、共同覆盖不少于 80%、方向余弦至少 0.90、数字编辑幅度为实拍换灯的 75%–125%。若试拍未通过，保留失败记录，至多允许调整一次屏幕距离或固定环境光比例后复拍。设备和人物已就绪时，首组实拍、取帧与预检仍估 20–30 分钟。 [原始准入门槛](2026-12-03-opposed-capture-edit-admission.md#下一批先取怎样的照片)

## 已验证的内容

Edge 无头浏览器两遍分别用时 15.003 秒和 15.005 秒。实际阶段转换比预设时刻最多晚 13 毫秒。独立逐像素读取两遍各四张全屏截图，均只有设定的 RGB 值。各阶段截图哈希一致。两次中途退出只留下初始档，等待跨过下一次切换时间后记录未变化，可以重新启动。首次无头运行因测试页未获得焦点而未进入全屏，显式激活测试页后复跑。原预检的 7 项回归通过。 [时间和截图哈希](2026-12-06-screen-light-capture-evidence.json)

该记录覆盖网页产生的数字画面、时间和状态。当前阶段没有新增真人照片，也没有测量实际屏幕出光。网页不会打开相机。浏览器的全屏 API 需由活动页面上的用户操作触发。 [全屏 API 条件](https://developer.mozilla.org/en-US/docs/Web/API/Element/requestFullscreen)

## 复验

在项目根目录中，使用已安装的 Node 和 Edge。两遍使用不同的输出目录。截图、浏览器临时配置及任何试拍原件保留在本机。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
& node tests/screen_light_capture.browser.cjs $edge "$b/screen-light-repro"
$env:PYTHONPATH = '.;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages'
& ./.tools/adaptive-env/Scripts/python.exe -m unittest discover -s tests -p test_warm_capture_preflight.py -q
~~~

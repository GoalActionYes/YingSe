# MP4 导出颜色标记试用版

本独立分支在「视频颜色一致试用」模式的 MP4 写入 BT.709 原色、BT.709 矩阵、有限范围及 sRGB 传递标记。渲染仍使用原有参考调色、强度和手动参数。ProRes MOV 继续采用原来的 Rec.709 剪辑交付路径，普通入口仍执行既有设置。

对两组已使用的人像，各取 0% 与 80% 强度实际导出。在此机器的 Chrome 无界面测试中，两组 80% 成片与工作台预览的 RGB8 平均差从 2.68／2.23 降为 1.82／1.47。试用版与旧版逐帧比较，四份 MP4 共 240 帧的解码 YUV 和呈现时间校验一致，四份预览 PNG 和对应的 MOV 逐字节一致。色差收益来自浏览器利用新标记显示相同的编码像素。操作系统、播放器和剪辑软件对这些标记的解释可能不同，外部 NLE 仍需实测。

本机 Edge 工作台回归通过图片导出、带音轨 MP4、撤销重做、工程恢复及边播边调。播放时连续变化的强度混合与基准相差最多 0.5 RGB8。

## 打开和回退

本机试用地址为 [映色 MP4 色彩标记试用版](http://127.0.0.1:9499/)。也可从本分支工作树运行，需沿用已有 Python、FFmpeg 和本机权重。以下命令使用单独的工程数据目录。

```powershell
$env:PYTHONPATH = '.'
& .tools/adaptive-env/Scripts/python.exe -X utf8 experimental/adaptive-reference-20261113/spatial_workbench.py --consistent-video-colors --port 9499 --data-dir dev-data/spatial-mp4-srgb
```

需要回退时，切回 [上一版工作台](http://127.0.0.1:9498/)，也可从 `2611e836146a83fc4bdce176fd617cd1f92ce9c2` 启动原有入口。需要供达芬奇等应用继续剪辑时，使用现有 [剪辑用 MOV 和 CUBE 工作流](OLD13_COURSE_EDITING_MOV.md)。这项工程改进用于减少交付时的颜色解释差异，跨场景肤色和参考风格保持需要单独通过原画质门槛。

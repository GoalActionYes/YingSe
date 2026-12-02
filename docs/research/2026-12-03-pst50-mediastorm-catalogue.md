# 影视飓风发布目录尚不能补齐 PST50 拍摄分组

PST50 的成对素材来自影视飓风素材库。影视飓风近期发布 CameraLogBench，包含 330 个 Log 原始视频和 77 个标明来源编号的显示版。新目录与 PST50 已有的 15 个不同时间码源标签没有精确交集，也没有公开的视频到成对静态图的角色映射。PST50 第 16–50 组继续封存。 [PST50 原拍摄库说明](https://arxiv.org/html/2506.13465#S4.SS1) · [CameraLogBench 固定发布](https://huggingface.co/datasets/mediatech-tech/MediaStormBench/tree/234a74607d82869c740eec0021584da5f4963eba/CameraLogBench)

## 核对范围

固定 CameraLogBench 版本 `234a746` 和 PST50 版本 `6ed86e3`。从新发布取得 `README.md`、`LICENSE`、`ground_truth.csv` 和 `videos.csv`，共 130,757 字节，逐件核对发布 Git blob。新资料按 CC BY-NC 4.0 用于本机课程研究。本轮没有下载或打开媒体，也没有运行模型。 [事前协议](../../experimental/adaptive-reference-20261113/pst50-mediastorm-catalogue-protocol.md) · [CameraLogBench 许可](https://huggingface.co/datasets/mediatech-tech/MediaStormBench/blob/234a74607d82869c740eec0021584da5f4963eba/CameraLogBench/LICENSE)

| 核查 | 结果 | 能支持的结论 |
| --- | --- | --- |
| 旧目录非空标签 | 16 个视频文件、15 个不同标签。新两份 CSV 的完整字段以及视频基名均无精确命中。 | 新目录用 `R001` 等发布号，407 个实拍条目的 `scene_source` 均为空。当前没有供旧标签查询的桥接字段。 |
| 两份视频目录的字节数 | 旧 41 个视频文件与新 330 个原始视频没有相同字节数。 | 排除这两份列出视频文件间的逐字节重复。转码、裁切或同一场景另一个镜头无法以此排除。 |
| 独立验收分组 | 未新增可确认的 PST50 原镜头或拍摄组。 | 原保留规则继续适用。将来必须有能对应目标、参考等角色的来源映射或同等证据。 |

## 新目录能提供的已知对照

77 个显示版各自用 `graded_from` 指向一个不同的 Log 原始编号。已核实同一组中的相机字段一致，父子各登记三个帧。显示版分为 38 个 `rec709`、26 个 `look`、13 个 `flat`。没有一个源编号同时带两个显示版。13 种按机身、Log 曲线与色域归类的组合各自都有 `rec709` 和 `look`，但来自不同原始编号。可按登记关系找到同一个源镜头的输入和一个发布显示端点。帧是否逐像素同位、不同源编号是否来自同一拍摄或共用同款创意配方，仍需另外验证。 [作者论文](https://arxiv.org/html/2611.32172v3) · [发布说明](https://huggingface.co/datasets/mediatech-tech/MediaStormBench/blob/234a74607d82869c740eec0021584da5f4963eba/CameraLogBench/README.md)

完整 77 项父子关系已保存在本机的 `report-a.json`。这个目录后续可用于安排少量有来路的开发对照，优先核对同源帧及技术转换，再确定是否存在可共享且可验证的创意变换。目前仍缺独立的跨场景参考—目标组资格。课程版 1.3 和完整画质目标按原安排。

## 复核与复现

两遍 Python 报告 SHA-256 均为 `94e73973d54846d39c60c683a827d0dfa4e06060094cec1e7f33fe6106c97224`。PowerShell 独立确认 77 个父子关系、41／330 个视频文件及字节数零交集。复现时通过固定发布取得目录文本，旧文件从 [PST50 封存审计](2026-11-18-pst50-reserve-audit.md) 和 [视频封装审计](2026-11-19-pst50-video-family-metadata.md) 取得。目录和完整回执保留本机。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$folder="$base/pst50-mediastorm-source-20261203-a"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/audit_pst50_mediastorm_catalogue.py $folder "$base/pst50-reserve-metadata-v1/video.json" "$base/pst50-video-family-all-v2/results.json" "$folder/report-new.json"
~~~

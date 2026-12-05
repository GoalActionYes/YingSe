# DGPST 首张成片改变了肤色方向，也改变了人物细节

在湖边人像 298，用作者公开的默认权重进行了普通两图对照。外部方法把肤色沿预期方向的响应从 13 号的 −6.6% 提高到 24.4%，脸部平均误差从 61.27 降到 45.37 RGB8。与此同时，浅色误差从 15.34 增到 31.84，整图误差从 16.08 增到 21.30。湖面偏青，面部结构细节发生可见变化。灰阶梯度余弦为 0.7865，低于沿用的 0.90 对齐线。首例未达画质或结构门槛。 [事前协议](../../experimental/adaptive-reference-20261113/dgpst-external-portrait-protocol.md) · [数值与文件身份](2026-12-06-dgpst-portrait-first-output-evidence.json) · [本机首张对照](../../outputs/adaptive-reference-20261113/dgpst-author-preflight-20261206/score-smoke/compare.png)

外部方法的空间颜色方向确实与旧版不同。因此保留这张成片供研究。若后续这些方向反复出现，下一项问题是能否提取颜色变化并用原目标结构完成高分辨率渲染。此例无法证明生成图是可替换的映色调色输出，做法也未解决人物环境协调。用原图维持结构、沿用已有 80% 强度和完整门槛仍是后续要求。定稿完成时，原协议的其他开发案例仍在独立本机任务中生成，尚无完整评估结果。 [已有颜色渲染的能力](2026-12-05-sage-native-grid-capacity.md)

## 固定版本与执行恢复

使用 DGPST 源码提交 `aada535bde5b87f9ece9a4af1c0628a93f46a342`，核对源码归档中 86 个 Git blob。两个作者权重文件的原发放大小通过 HTTP 范围响应核验；另外两份 IP-Adapter 文件与 Hugging Face 发布的 SHA-256 相同。作者生成检查点含 651 个张量；用 PyTorch 的仅权重读取核对了其中 520 个图像编码器张量。适配器把实际生成所需的 596 个检查点张量严格载入，包括作者的图像编码器。训练损失和可选蒙版分支未参与默认推理；小波层沿用作者生成初始化。调用一次作者生成函数，保留默认初始化方式和计算步数，跳过作者评估壳默认的 4,096 次重复测速。 [作者实现及运行配置](https://github.com/wangxb29/DGPST/tree/aada535bde5b87f9ece9a4af1c0628a93f46a342) · [方法论文](https://openaccess.thecvf.com/content/ICCV2025/html/Wang_Domain_Generalizable_Portrait_Style_Transfer_ICCV_2025_paper.html) · [固定 IP-Adapter 版本](https://huggingface.co/h94/IP-Adapter/tree/018e402774aeeddd60609b4ecdb7e298259dc729)

首遍使用本机 FP32、图像编码器留在 CPU 的配置，在 600 秒时由监控进程结束。两个反演阶段已走完，最后生成只完成 3／29 个记录步，无成片。当时一次驱动采样显示显存仅余 40 MiB。第二遍在同样输入、权重、步数下，把闲置的 VAE 与文本编码器停放在 CPU，调用它们时仍用原 CUDA 计算。模型加载约 17.14 秒，生成约 58.42 秒，产物原生为 512 × 688，PyTorch 可见的峰值 CUDA 分配为 6,794,780,672 字节。该时间不包含最初的取件和目录准备；两个过程未同时产出成片，因此没有第一遍像素等价证据。独立的调用桥检查验证了正常返回与异常退出均归还驻留，4 项既有工作台回归通过。

下载后核对的四份新权重合计 6,779,515,293 字节。整文件请求一开始未显示文件增长；终止时另外残留了 4,009,570,304 字节未完成数据，随后分段下载取得完整文件。实际传输因此超过事前 7 GB 预算。以后先用小范围检查确认可用的分段，再开始大文件下载。照片、权重、依赖、临时文件与成片只留本机，工作台产品依赖和版本未改。

## 本机复现

复用固定本机权重目录与已核验的隔离依赖。原作者要求的 Diffusers 0.26.1、Transformers 4.46.3、Hugging Face Hub 0.25.0、Tokenizers 0.20.3（CPython 3.12 对应 wheel）按 PyPI 文件哈希取件；GPU 运行使用本机已有 PyTorch 2.6.0+cu124。未在既有软件解释器里降级安装。推理端禁用网络，所有来源输入和固定环境按上文分析说明准备。

~~~powershell
$root = (Get-Location).Path
$b = "$root/outputs/adaptive-reference-20261113"
$r = "$root/experimental/adaptive-reference-20261113"
$a = "$b/dgpst-author-preflight-20261206"
$src = "$a/unpacked/DGPST-aada535bde5b87f9ece9a4af1c0628a93f46a342"
$sd = "$root/.tools/StyleGallery-audit/source/pretrained_models/runwayml_stable-diffusion-v1-5"
$py = "$root/.tools/vision-advisor-env/Scripts/python.exe"
$gallery = "$b/sage-gallery-source-20261205"
$env:PYTHONPATH = "$src;$a/wheel-runtime;$root/.tools/StyleGallery-audit/vendor;$root/.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$root/.tools/ModFlows-audit/vendor"
$env:HF_HOME = "$a/hf-offline-cache"
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:USE_TF = '0'
$env:OMP_NUM_THREADS = '2'
$env:OPENBLAS_NUM_THREADS = '2'
& $py -X utf8 "$r/probe_dgpst_author_portrait.py" $a $sd "$gallery/298_content.jpg" "$gallery/298_reference.jpg" "$a/smoke-298-recheck" --park-inactive
~~~

评分脚本使用 [现有普通双图评分环境](2026-12-06-achromatic-diffusion-matching.md#复现)，读取对应的完成回执和原生图后，再打开作者对照和测区。复核新跑的本机文件应与首次输出分别保留；重复生成的身份另记。

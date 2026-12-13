"""Offline presentation fallback. Embeds existing measured media without transcoding."""
import base64
import hashlib
import json
from argparse import ArgumentParser
from pathlib import Path
from panels import read, digest


def build(root):
    charts={x["id"]:root/"04-全部对照"/x["board"] for x in read(root/"05-实验与核验"/"逐图证据.json")}
    video=sorted((root/"03-成片与色表").glob("映色_*.mp4"))
    assert len(video)==4
    face=next((root/"04-全部对照").glob("*B02_0068_*.png"))
    rows=[
        ("海滩","从一张木屋参考，调一张海滩原片",charts["T13"],
         "按已知胶片处理还原，参考曲线 8.65，13 号 13.38，作者原模型 61.43，剪映 36.62。数值为 RGB8 误差，越低越接近核验图。"),
        ("换墙","保住暖调，少受参考背景的干扰",face,
         "五张人像共用一对参考。只换合成墙色后，13 号的脸颊变化平均 6.98，新曲线为 0。不能由这一对参考推断所有光照。"),
        ("遮挡","人物被挡住时，背景会不会跳色？",video[3],
         "绿色框里的原始像素相同。人物处人为加入遮挡后，13 号输出的窗户变了 6.40 级，参考曲线变了 0.11 级。画面为半速无声对照，数据来自原速 MOV。"),
        ("找帧","同帧任务，从 192 帧里找到参考对应画面",video[0],
         "参考由 3.375 秒的源帧施加已知调色生成。匹配通过后，全段复用固定映射。实际 MOV 的最差帧与色表回放平均差 0.77。"),
        ("人物","手部经过脸旁，核对肤色与衣服",video[1],
         "实拍人物，合成背景和测试音轨。软件自动找到了第 1 秒的对应帧。"),
        ("切镜","两种调法，一张晚霞参考",video[2],
         "13 号为每帧计算分区变化，参考曲线在不同镜头共享整体彩色关系。实际剪辑应检查每个镜头。"),
        ("帽子","对剪映的严重退步",charts["T03"],
         "15 组开发实测，参考曲线 12 胜 1 平 2 负。这里误差为 19.97，高于剪映的 13.78。主指标失分，完整画质验收没有通过。"),
        ("原色","原本没有调色需求时，算法仍可能误调",charts["U18"],
         "24 张新照片里有 7 张比 13 号严重退步。这里原片已经是核验图，参考曲线误差却达到 39.82。保留原片和默认 13 号，曲线只供选用。")]
    data=[]
    for name,title,f,note in rows:
        data.append(dict(name=name,title=title,mime="image/png" if f.suffix==".png" else "video/mp4",
                         bytes=base64.b64encode(f.read_bytes()).decode(),note=note))
    template=(Path(__file__).parent/"views/backup.html").read_text(encoding="utf-8")
    packed=template.replace("__MEDIA__",json.dumps(data,separators=(",",":"),ensure_ascii=False))
    dest=root/"07-回退与环境"/"现场备用演示.html"
    dest.write_text(packed,encoding="utf-8")
    decoded=dest.read_text(encoding="utf-8").split('id="assets">',1)[1].split('</script>',1)[0]
    saved=json.loads(decoded)
    assert len(saved)==8 and 'src="http' not in packed
    for r,expected in zip(saved,rows):
        raw=base64.b64decode(r["bytes"],validate=True)
        assert hashlib.sha256(raw).hexdigest()==digest(expected[2])
    print(dest.name,len(rows),dest.stat().st_size,"bytes all source files match")


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("root",type=Path)
    build(parser.parse_args().root)

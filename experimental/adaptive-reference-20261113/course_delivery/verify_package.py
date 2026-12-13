"""Read-only handoff audit. Do not index or open user projects."""
import argparse
from hashlib import file_digest
import json
from pathlib import Path
import sys


def sha(p):
    with p.open("rb") as handle:
        return file_digest(handle,"sha256").hexdigest()


def verify(folder, *, hardware=True):
    root=folder.resolve()
    manifest=root/"07-回退与环境/文件核对表.json"
    info=json.loads(manifest.read_text(encoding="utf-8"))
    files=info["files"]
    total=sum(item["size"] for item in files)
    if len(files)<100 or not total:
        raise ValueError("清单为空或缺项。")
    print(f"映色  /  {len(files):,} 个文件  /  {total/2**30:.2f} GiB")
    print("正在核对交付文件。不会读取新增项目或用户导入的素材。",flush=True)
    bad=[]
    last=-1
    size=0
    for row in files:
        rel=Path(row["path"])
        if rel.is_absolute() or ".." in rel.parts or "dev-data" in rel.parts:
            raise ValueError("清单包含不属于本次交接的目录。")
        f=root/rel
        try:
            if not f.is_file() or f.stat().st_size!=row["size"] or sha(f)!=row["sha256"]:
                bad.append(rel.as_posix())
        except OSError:
            bad.append(rel.as_posix())
        size+=row["size"]
        if size*10//total>last:
            last=size*10//total
            print(f"{last*10}%",end=" ",flush=True)
    print()
    if bad:
        print("以下文件丢失或内容变化，先用现场备用演示，不要覆盖旧项目。")
        for b in bad[:30]:
            print("  ",b)
        print("共",len(bad),"项需要检查。")
        return 1
    print("文件大小和 SHA-256 均与本机交付清单一致。")
    if hardware:
        try:
            import torch
            if not torch.cuda.is_available():
                raise RuntimeError("系统没有报告可用的 CUDA 设备")
            torch.zeros(1,device="cuda").cpu()
            print("设备已就绪",torch.cuda.get_device_name(0),"  PyTorch",torch.__version__)
        except Exception as exc:
            print("无法使用 CUDA。请先播放本目录中的现场备用演示。",str(exc)[:200])
            return 2
    print("这项检查不代表审美、剪辑软件兼容性或完整画质验收。")
    return 0


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument("--files-only",action="store_true")
    args=parser.parse_args()
    sys.exit(verify(args.root,hardware=not args.files_only))

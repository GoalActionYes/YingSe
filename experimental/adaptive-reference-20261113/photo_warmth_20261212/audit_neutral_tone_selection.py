import json
from pathlib import Path

def absolute_metrics(suite, regions):
    for region, row in regions.items():
        if suite == "neg":
            for role, values in row["absolute"].items():
                yield f"{region}/{role}/absolute", values["mae"]
        elif suite == "wall":
            for check, value in row["errors"].items():
                if check.endswith("_matches_original_mae") or check.endswith("_matches_authored_mae"):
                    yield f"{region}/{check}", value
        else:
            for light, values in row["response"].items():
                yield f"{region}/{light}-off/absolute", values["off_matches_original_mae"]
                if suite == "skin" and region.startswith("screen_"):
                    yield f"{region}/{light}-on/absolute", values["on_matches_authored_mae"]

if __name__ == "__main__":
    import sys
    folder=Path(sys.argv[1])
    parent=json.loads((folder/"workbench-summary.json").read_text(encoding="utf8"))
    results={}
    for name,values in parent["cases"].items():
        suite=name.split("/")[0]
        base=dict(absolute_metrics(suite, values["regions"]["13"]))
        after=dict(absolute_metrics(suite, values["regions"]["anchored"]))
        assert base.keys()==after.keys()
        minimum={metric: min(value,after[metric]) for metric,value in base.items()}
        key=max(minimum,key=minimum.get)
        results[name]={"can_pass_absolute": minimum[key]<=3, "worst_check": key,
                       "lower_bound": minimum[key], "13": base[key], "anchored": after[key]}
    result={"eliminated": sum(not row["can_pass_absolute"] for row in results.values()),
            "total": len(results), "cases": results}
    (folder/"binary-selection-bound.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(result["eliminated"],"/",result["total"])
    for name, row in results.items():
        print(name, round(row["lower_bound"],3),row["worst_check"])

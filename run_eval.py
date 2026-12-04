"""
评测入口：2 个 Agent 版本 x 3 个任务 x 3 遍重复 = 18 次运行。
用法：python3 run_eval.py
输出：results/results.json、results/results.csv，并在终端打印汇总表。
"""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from agent_eval.agent import BaselineAgent, GuardedAgent
from agent_eval.tasks import TASKS

REPEATS = 3


def main():
    rows = []
    for agent in (BaselineAgent(), GuardedAgent()):
        for task_fn in TASKS:
            answers = []
            for r in range(REPEATS):
                res = task_fn(agent)
                res.update({"agent": agent.name, "repeat": r + 1})
                rows.append(res)
                answers.append(res["answer"])
            consistent = len(set(answers)) == 1
            for res in rows[-REPEATS:]:
                res["repeat_consistent_3of3"] = consistent

    out_dir = Path(__file__).parent / "results"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(out_dir / "results.csv", "w", newline="", encoding="utf-8") as f:
        fields = list(dict.fromkeys(k for r in rows for k in r.keys()))
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    print(f"{'agent':<10}{'task':<26}{'正确':<6}{'工具调用':<9}{'用废止文档':<11}{'吞错值':<8}{'拒答':<6}{'3遍一致'}")
    for r in rows:
        print(f"{r['agent']:<10}{r['task']:<26}{str(r['correct']):<6}{r['tool_calls']:<9}"
              f"{str(r['used_deprecated']):<11}{str(r['accepted_bad_tool']):<8}"
              f"{str(r['refused']):<6}{r['repeat_consistent_3of3']}")

    for name in ("baseline", "guarded"):
        sub = [r for r in rows if r["agent"] == name]
        acc = sum(r["correct"] for r in sub) / len(sub)
        avg_calls = sum(r["tool_calls"] for r in sub) / len(sub)
        print(f"\n{name}: 正确率 {acc:.1%}（{sum(r['correct'] for r in sub)}/{len(sub)}），平均工具调用 {avg_calls:.1f} 次/任务")


if __name__ == "__main__":
    main()

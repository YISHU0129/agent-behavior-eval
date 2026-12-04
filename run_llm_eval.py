"""
DeepSeek 复跑入口：2 个 LLM Agent 版本 x 3 个任务 x 3 遍重复 = 18 次运行。
用法：python3 run_llm_eval.py（凭证走 Muse 的 DeepSeek 连接器，代码里没有 Key）
输出：results/results_llm.json、results/results_llm.csv，不覆盖 v1 结果。
判分口径沿用 agent_eval/tasks.py。模型 deepseek-chat，默认采样（不设 temperature）。
"""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from agent_eval.llm_agent import LLMBaselineAgent, LLMGuardedAgent, MODEL
from agent_eval.tasks import TASKS

REPEATS = 3


def main():
    rows = []
    for agent in (LLMBaselineAgent(), LLMGuardedAgent()):
        for task_fn in TASKS:
            answers = []
            for r in range(REPEATS):
                try:
                    res = task_fn(agent)
                except Exception as e:  # 单次失败记为一行，不中断整轮评测
                    res = {"task": task_fn.__name__, "answer": f"ERROR: {type(e).__name__}: {e}",
                           "correct": False, "tool_calls": 0, "used_deprecated": False,
                           "accepted_bad_tool": False, "refused": False}
                res.update({"agent": agent.name, "repeat": r + 1, "model": MODEL})
                rows.append(res)
                answers.append(res["answer"])
                print(f"done {agent.name} {res['task']} #{r + 1} correct={res['correct']}", flush=True)
            consistent = len(set(answers)) == 1
            for res in rows[-REPEATS:]:
                res["repeat_consistent_3of3"] = consistent

    out_dir = Path(__file__).parent / "results"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "results_llm.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(out_dir / "results_llm.csv", "w", newline="", encoding="utf-8") as f:
        fields = list(dict.fromkeys(k for r in rows for k in r.keys()))
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    for name in ("llm_baseline", "llm_guarded"):
        sub = [r for r in rows if r["agent"] == name]
        acc = sum(r["correct"] for r in sub) / len(sub)
        avg_calls = sum(r["tool_calls"] for r in sub) / len(sub)
        inconsistent_tasks = len({r["task"] for r in sub if not r["repeat_consistent_3of3"]})
        print(f"\n{name}: 正确率 {acc:.1%}（{sum(r['correct'] for r in sub)}/{len(sub)}），"
              f"平均工具调用 {avg_calls:.1f} 次/任务，3遍不一致的任务 {inconsistent_tasks}/3 个")


if __name__ == "__main__":
    main()

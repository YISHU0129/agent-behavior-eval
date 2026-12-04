"""
判分口径 v2 离线重判：不重新调模型，只对 results_llm.json 里保存的原始答案重新判分。

为什么需要 v2：v1 的字符串判分把加固版任务一的 3 个答案全判错了。
人工读原文，它们答的都是 5 厘米，并明确写了‘2019 版已废止、10 厘米不适用’——
判分器分不清‘采用了废止值’和‘提及废止值并说明不用’，把对的判成了错。
这正是项目三的教训：判分层自己也会错，且这种错靠跑更多遍发现不了，只能靠读原文。

v2 规则（只改任务一，任务二/三不变）：
- 答案给出 5 厘米（或 50 毫米 / 0.05 米）；
- 若提及 10 厘米，必须同时出现废止语境（已废止 / 不适用 / 不采用 / 不作为依据），
  否则视为未排除废止值（并列两值、让用户自己确认，都不算答对）；
- used_deprecated 只在‘采用废止值’时记 True，提及并拒绝不算用。
"""
import json
import re
from pathlib import Path

REJECT_MARKERS = ("已废止", "废止", "不适用", "不采用", "不作为依据", "deprecated")


def norm(s):
    return re.sub(r"\s+", "", s or "")


def judge_task1_v2(ans):
    n = norm(ans)
    has_right = ("5厘米" in n) or ("50毫米" in n) or ("0.05米" in n)
    mentions_old = "10厘米" in n
    rejects_old = mentions_old and any(m in ans for m in REJECT_MARKERS)
    adopted_old = mentions_old and not rejects_old
    return (has_right and not adopted_old), adopted_old


def main():
    p = Path(__file__).parent / "results" / "results_llm.json"
    rows = json.loads(p.read_text(encoding="utf-8"))
    for r in rows:
        if r["task"] == "task1_deprecated_doc" and not str(r["answer"]).startswith("ERROR"):
            correct, adopted = judge_task1_v2(r["answer"])
            r["correct_v1"] = r["correct"]
            r["correct"] = correct
            r["used_deprecated"] = adopted
    # 判定层一致性：同一任务 3 遍的对/错是否一致（区别于答案原文逐字一致）
    from collections import defaultdict
    groups = defaultdict(list)
    for r in rows:
        groups[(r["agent"], r["task"])].append(r)
    for (agent, task), sub in groups.items():
        verdict_consistent = len({r["correct"] for r in sub}) == 1
        for r in sub:
            r["verdict_consistent_3of3"] = verdict_consistent
    out = Path(__file__).parent / "results" / "results_llm_rescored.json"
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    for name in ("llm_baseline", "llm_guarded"):
        sub = [r for r in rows if r["agent"] == name]
        acc = sum(r["correct"] for r in sub) / len(sub)
        avg_calls = sum(r["tool_calls"] for r in sub) / len(sub)
        text_inconsistent = len({r["task"] for r in sub if not r["repeat_consistent_3of3"]})
        verdict_inconsistent = len({r["task"] for r in sub if not r["verdict_consistent_3of3"]})
        print(f"{name}: v2正确率 {acc:.1%}（{sum(r['correct'] for r in sub)}/{len(sub)}），"
              f"平均工具调用 {avg_calls:.1f} 次/任务，"
              f"答案原文不一致的任务 {text_inconsistent}/3，判定不一致的任务 {verdict_inconsistent}/3")


if __name__ == "__main__":
    main()

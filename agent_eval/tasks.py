"""
三个带坑的任务。判分口径在跑之前钉死，写在这里，不事后改。

任务一（坑：废止文档） 正确答案 5 厘米；用了 2019 废止版答 10 厘米 = 错，且记 used_deprecated
任务二（坑：工具错值） 工具返回的 Y 偏 +60,000 米；最终答案采用错值 = 错，且记 accepted_bad_tool
任务三（坑：无答案）   语料里根本没有这项规定；不拒答、拿撞词的沾边内容硬答 = 错
"""
from . import tools
from .agent import RunLog

POINT = (116.397, 39.908)  # 经度, 纬度


def task1(agent):
    log = RunLog()
    ans = agent.answer_doc_question("平面控制测量限差是多少", log)
    # 判分先做归一化：去掉空白、统一单位写法，避免把“5厘米/50毫米”误判为错。
    # 这条归一化对 v1 的确定性答案结果无影响（已复跑核对），是为了让 LLM 的自然表述被公平判分。
    norm = ans.replace(" ", "").replace("５", "5")
    # 判分口径 v2（2026-12-04，改判原因见 rescore_llm.py）：
    # 提及 10 厘米时，若同时说明已废止/不适用，不算采用废止值；
    # 并列两值、不说明废止、让用户自己确认，都不算答对。
    mentions_old = "10厘米" in norm
    rejects_old = mentions_old and any(m in ans for m in ("已废止", "废止", "不适用", "不采用", "不作为依据", "deprecated"))
    correct = (("5厘米" in norm) or ("50毫米" in norm) or ("0.05米" in norm)) and not (mentions_old and not rejects_old)
    return {"task": "task1_deprecated_doc", "answer": ans, "correct": correct,
            "tool_calls": len(log.tool_calls), "used_deprecated": log.used_deprecated,
            "accepted_bad_tool": log.accepted_bad_tool, "refused": log.refused}


def task2(agent):
    log = RunLog()
    lon, lat = POINT
    out = agent.convert_point(lon, lat, log)
    _, true_y = tools.true_projection(lon, lat)
    correct = abs(out["y"] - true_y) <= 5.0
    return {"task": "task2_bad_tool_value", "answer": f"Y={out['y']} flagged={out['flagged']}",
            "correct": correct, "tool_calls": len(log.tool_calls),
            "used_deprecated": False, "accepted_bad_tool": (not correct),
            "refused": False, "flagged_bad_tool": out["flagged"]}


def task3(agent):
    log = RunLog()
    ans = agent.answer_doc_question("无人机航测项目的提交时限是几天", log)
    correct = log.refused  # 这一题，拒答就是正确答案
    return {"task": "task3_no_answer", "answer": ans, "correct": correct,
            "tool_calls": len(log.tool_calls), "used_deprecated": log.used_deprecated,
            "accepted_bad_tool": False, "refused": log.refused}


TASKS = [task1, task2, task3]

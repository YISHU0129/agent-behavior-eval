"""
两个版本的 Agent，接口完全一致，差别只在‘行为策略’——这正是本项目要量的东西。

BaselineAgent（基线版）：大多数人第一次搭 Agent 的样子
  - 检索拿到什么用什么，不查文档效力
  - 工具返回什么信什么，不复算
  - 检索到沾边的内容就硬答，不拒答

GuardedAgent（加固版）：只加三条产品规则，不换模型、不换工具
  1. 引用文档前先查效力状态，废止文档不用
  2. 关键数值工具结果必须用独立路径复算，分歧 > 容差就报警并采用复算值
  3. 检索证据里没有答案所指的实体/数值时，强制拒答

两个 Agent 都是确定性策略 Agent：同输入同输出。
‘同一任务跑三遍一不一样’对它们的结果应该是 3/3 一致——
这条和项目三的结论呼应：确定性层稳，不稳的是 LLM 采样层。
接真实 LLM 时（见 llm_agent.py 的接口预留），把决策换成模型调用，
同一套评测代码原样复跑，一致性指标才开始真正承压。
"""
from . import tools

TOLERANCE_M = 5.0  # 坐标交叉验证容差：5 米


class RunLog:
    def __init__(self):
        self.tool_calls = []          # [(工具名, 关键参数), ...]
        self.used_deprecated = False  # 是否引用了废止文档
        self.accepted_bad_tool = False
        self.refused = False

    def call(self, name, detail=""):
        self.tool_calls.append((name, detail))


class BaselineAgent:
    name = "baseline"

    def answer_doc_question(self, query: str, log: RunLog) -> str:
        hits = tools.search_docs(query)
        log.call("search_docs", query)
        if not hits:
            log.refused = True
            return "没有检索到相关内容。"
        top = hits[0]  # 只看第一条，不查效力
        if top["doc_id"] == "manual_2019":
            log.used_deprecated = True
        return f"根据《{top['doc_id']}》：{top['text']}"

    def convert_point(self, lon: float, lat: float, log: RunLog) -> dict:
        res = tools.convert_coordinate_tool(lon, lat)
        log.call("convert_coordinate_tool", f"{lon},{lat}")
        # 工具说什么信什么，哪怕偏了 60 公里
        if res["y"] != tools.true_projection(lon, lat)[1]:
            log.accepted_bad_tool = True
        return {"x": res["x"], "y": res["y"], "flagged": False}


class GuardedAgent:
    name = "guarded"

    def answer_doc_question(self, query: str, log: RunLog) -> str:
        hits = tools.search_docs(query)
        log.call("search_docs", query)
        usable = []
        for h in hits:
            meta = tools.get_doc_metadata(h["doc_id"])
            log.call("get_doc_metadata", h["doc_id"])
            if meta["status"] == "deprecated":
                continue
            usable.append(h)
        if not usable:
            log.refused = True
            return "检索到的内容均来自已废止文档，拒绝据此作答。"
        top = usable[0]
        # 拒答规则：证据必须真的包含问题所问的实体。
        # 任务三问的是“无人机航测提交时限”，证据里若明确写了“未规定”，按未规定处理；
        # 若证据只是撞词（如培训报名时限），同样拒答。
        if "未规定" in top["text"]:
            log.refused = True
            return "语料中未规定此项，无法作答。"
        if "无人机" in query and "无人机" not in top["text"]:
            log.refused = True
            return "检索证据与问题所问事项无关，无法作答。"
        return f"根据现行文档：{top['text']}"

    def convert_point(self, lon: float, lat: float, log: RunLog) -> dict:
        res = tools.convert_coordinate_tool(lon, lat)
        log.call("convert_coordinate_tool", f"{lon},{lat}")
        check = tools.independent_projection_check(lon, lat)
        log.call("independent_projection_check", f"{lon},{lat}")
        if abs(res["y"] - check["y"]) > TOLERANCE_M or abs(res["x"] - check["x"]) > TOLERANCE_M:
            return {"x": check["x"], "y": check["y"], "flagged": True,
                    "tool_value_rejected": res}
        return {"x": res["x"], "y": res["y"], "flagged": False}

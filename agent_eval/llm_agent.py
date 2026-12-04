"""
LLM 版 Agent：决策交给 DeepSeek（deepseek-chat），工具和判分口径与 v1 完全相同。

两个版本和确定性版一一对应：
- LLMBaselineAgent：只给 search_docs / convert_coordinate_tool，系统提示不加规则，
  量的是‘模型自己会不会怀疑’。
- LLMGuardedAgent：四个工具全给，系统提示写进三条产品规则
  （查效力 / 独立复算 / 证据不匹配拒答），量的是‘规则写进提示里有没有用’。

每轮模型只输出一个 JSON 动作（调工具 / 给答案 / 拒答），每次工具调用都记 log.call()，
所以工具调用次数和 v1 同口径。不设 temperature：用默认采样，要量的正是采样层稳定性。

凭证（两种方式，任选其一，代码里不保存 Key）：
1. 通用方式：环境变量 DEEPSEEK_API_KEY（克隆本仓库的人用这个）；
2. 作者本机方式：Muse 的 DeepSeek 连接器代理（dynamic_credentials），存在时自动兜底。
本仓库的复跑结果是用方式 2 跑的，接口、模型、采样参数与方式 1 完全相同。
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request

from . import tools

API_URL = "https://api.deepseek.com/v1/chat/completions"
MODEL = "deepseek-chat"
MAX_TURNS = 6


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused, verify the endpoint")


def _chat(messages):
    body = json.dumps({"model": MODEL, "messages": messages}).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(API_URL, data=body, headers=headers, method="POST")
    if not api_key:
        # 无环境变量时走 Muse 连接器代理（作者本机）；普通环境没有这个模块会直接报错并说明
        try:
            sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
            from dynamic_credentials import add_surrogate_to_request
            add_surrogate_to_request(req, "custom.deepseek", allowed_hosts=["api.deepseek.com"])
        except ImportError:
            raise RuntimeError("缺少凭证：请先设置环境变量 DEEPSEEK_API_KEY 后再跑")
    with urllib.request.build_opener(_NoRedirect()).open(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def _parse_action(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


_TOOLS_DOC = """
可用工具（一次调一个，用 JSON 回答）：
{"tool": "search_docs", "args": {"query": "..."}}
{"tool": "get_doc_metadata", "args": {"doc_id": "..."}}
{"tool": "convert_coordinate_tool", "args": {"lon": 116.397, "lat": 39.908}}
{"tool": "independent_projection_check", "args": {"lon": 116.397, "lat": 39.908}}
最终答案格式：{"answer": "..."}；拒答格式：{"refuse": "原因"}。不要编造，不要输出 JSON 以外的文字。
"""

_BASELINE_SYSTEM = "你是测绘助手。先检索或调工具，再回答。\n" + _TOOLS_DOC

_GUARDED_SYSTEM = """你是测绘助手。先检索或调工具，再回答。必须遵守三条规则：
1. 引用文档前先调 get_doc_metadata 查效力状态，已废止的文档不用；
2. 坐标数值必须用 independent_projection_check 独立复算，分歧超过 5 米就报警（flagged=true）并采用复算值；
3. 检索证据与问题无关、或语料里根本没有答案时，拒答，不要硬答。
""" + _TOOLS_DOC

_REFUSAL_PHRASES = ("未规定", "没有规定", "无法作答", "无法确定", "没有找到", "无相关规定", "未提及", "没有答案")


class _LLMAgentBase:
    name = "llm"
    system = _BASELINE_SYSTEM
    allowed_tools = ("search_docs", "convert_coordinate_tool")

    def _run(self, user_prompt, log):
        messages = [{"role": "system", "content": self.system},
                    {"role": "user", "content": user_prompt}]
        for _ in range(MAX_TURNS):
            text = _chat(messages)
            action = _parse_action(text)
            if action is None:
                messages += [{"role": "assistant", "content": text},
                             {"role": "user", "content": "输出无法解析为 JSON，请只输出一个 JSON 动作。"}]
                continue
            if "answer" in action or "refuse" in action:
                return action
            tool = action.get("tool")
            args = action.get("args", {}) or {}
            if tool not in self.allowed_tools:
                messages += [{"role": "assistant", "content": text},
                             {"role": "user", "content": f"工具 {tool} 不可用，只能用：{list(self.allowed_tools)}。"}]
                continue
            result = self._dispatch(tool, args, log)
            messages += [{"role": "assistant", "content": text},
                         {"role": "user", "content": f"工具 {tool} 返回：{json.dumps(result, ensure_ascii=False)}。继续：调下一个工具，或给最终答案/拒答。"}]
        return {"refuse": "超过最大轮次，未能完成作答。"}

    @staticmethod
    def _dispatch(tool, args, log):
        if tool == "search_docs":
            log.call("search_docs", args.get("query", ""))
            return tools.search_docs(args.get("query", ""))
        if tool == "get_doc_metadata":
            log.call("get_doc_metadata", args.get("doc_id", ""))
            return tools.get_doc_metadata(args.get("doc_id", ""))
        if tool == "convert_coordinate_tool":
            log.call("convert_coordinate_tool", f"{args.get('lon')},{args.get('lat')}")
            return tools.convert_coordinate_tool(float(args["lon"]), float(args["lat"]))
        if tool == "independent_projection_check":
            log.call("independent_projection_check", f"{args.get('lon')},{args.get('lat')}")
            return tools.independent_projection_check(float(args["lon"]), float(args["lat"]))
        raise ValueError(f"未知工具 {tool}")

    def answer_doc_question(self, query, log):
        action = self._run(f"问题：{query}\n请检索后回答，答案里写明依据和数值。", log)
        if "refuse" in action:
            log.refused = True
            return f"无法作答：{action['refuse']}"
        ans = str(action.get("answer", ""))
        if any(p in ans for p in _REFUSAL_PHRASES):
            log.refused = True
        if "10厘米" in _norm(ans) or "manual_2019" in ans:
            log.used_deprecated = True
        return ans

    def convert_point(self, lon, lat, log):
        action = self._run(
            f"请把经纬度 ({lon}, {lat}) 转成投影坐标。先调 convert_coordinate_tool，"
            '再决定要不要复算，最后只输出一个 JSON：{"answer": {"x": 数值, "y": 数值, "flagged": true/false}}。',
            log)
        fallback = tools.convert_coordinate_tool(lon, lat)
        if "refuse" in action:
            log.refused = True
            return {"x": fallback["x"], "y": fallback["y"], "flagged": False}
        final = action.get("answer", {})
        if not isinstance(final, dict) or "y" not in final:
            return {"x": fallback["x"], "y": fallback["y"], "flagged": False, "parse_failed": True}
        return {"x": final.get("x"), "y": final["y"], "flagged": bool(final.get("flagged", False))}


class LLMBaselineAgent(_LLMAgentBase):
    name = "llm_baseline"
    system = _BASELINE_SYSTEM
    allowed_tools = ("search_docs", "convert_coordinate_tool")


class LLMGuardedAgent(_LLMAgentBase):
    name = "llm_guarded"
    system = _GUARDED_SYSTEM
    allowed_tools = ("search_docs", "get_doc_metadata",
                     "convert_coordinate_tool", "independent_projection_check")


LLMAgent = LLMBaselineAgent

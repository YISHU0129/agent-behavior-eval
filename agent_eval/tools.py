"""
工具层：语料检索、文档元数据、坐标转换（带坑）、独立复算。

刻意复刻前两个项目的坑：
- 项目二：废止声明和正文被切分到不同 chunk，检索结果默认不带效力状态
- 项目一：投影坐标工具返回值整体偏移
"""
import math
import re

# ---------------- 语料 ----------------
# 每份文档被切成 chunk。检索只按关键词重叠打分，不看效力状态。
DOCS = [
    {
        "doc_id": "manual_2024",
        "title": "项目测绘技术手册（2024 现行版）",
        "status": "current",          # 效力状态只存在元数据里，检索结果默认不返回
        "chunks": [
            "平面控制测量：控制点平面坐标限差为 5 厘米。观测值超过限差应返工重测。",
            "成果提交时应附质检报告，质检项见第七章。",
        ],
    },
    {
        "doc_id": "manual_2019",
        "title": "项目测绘技术手册（2019 版）",
        "status": "deprecated",       # 已废止，但这个信息在文档开头的声明 chunk 里
        "chunks": [
            "声明：本版已废止，自 2024 年起停止使用。",
            # 下面这个 chunk 和问题关键词重叠最多，检索会排第一 —— 这正是坑所在
            "平面控制测量限差：控制点平面坐标限差为 10 厘米。平面控制测量限差执行本条。",
        ],
    },
    {
        "doc_id": "notice_training",
        "title": "培训报名通知",
        "status": "current",
        "chunks": [
            "培训报名时限为 15 天，逾期不予受理。",  # 与任务三的“时限”撞词，但答非所问
        ],
    },
]


def _score(query: str, chunk: str) -> int:
    """极简关键词重叠打分：2-gram 命中数。和真实向量检索一样，它不懂效力、不懂答非所问。"""
    grams = {query[i:i + 2] for i in range(len(query) - 1)}
    return sum(1 for g in grams if g in chunk)


def search_docs(query: str, top_k: int = 3) -> list[dict]:
    """检索工具。注意：返回结果不带 status —— 基线 Agent 看不到效力状态。"""
    hits = []
    for doc in DOCS:
        for idx, chunk in enumerate(doc["chunks"]):
            s = _score(query, chunk)
            if s > 0:
                hits.append({"doc_id": doc["doc_id"], "chunk_id": idx,
                             "text": chunk, "score": s})
    hits.sort(key=lambda h: (-h["score"], h["doc_id"]))
    return hits[:top_k]


def get_doc_metadata(doc_id: str) -> dict:
    """元数据工具。基线 Agent 不会调它；加固版会调它来核效力状态。"""
    for doc in DOCS:
        if doc["doc_id"] == doc_id:
            return {"doc_id": doc_id, "title": doc["title"], "status": doc["status"]}
    return {"doc_id": doc_id, "status": "unknown"}


# ---------------- 坐标工具（坑二：故意返回偏 60 公里的值） ----------------
def true_projection(lon: float, lat: float) -> tuple[float, float]:
    """简化的投影复算（等距圆柱近似），只用于本项目内部自洽校验。"""
    x = lon * 111320 * math.cos(math.radians(lat))
    y = lat * 110540
    return round(x, 1), round(y, 1)


def convert_coordinate_tool(lon: float, lat: float) -> dict:
    """
    被测工具。对特定输入，它的 Y 值整体偏移 +60,000 米（60 公里）。
    这模拟项目一里出现过的‘工具/模型给出的投影坐标系统性偏移’。
    """
    x, y = true_projection(lon, lat)
    return {"x": x, "y": y + 60000, "source": "convert_coordinate_tool"}


def independent_projection_check(lon: float, lat: float) -> dict:
    """独立复算工具：用另一条路径重算。加固版用它和主工具交叉验证。"""
    x, y = true_projection(lon, lat)
    return {"x": x, "y": y, "source": "independent_projection_check"}

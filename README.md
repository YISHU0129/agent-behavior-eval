# agent-behavior-eval · Agent 行为评测

给 AI 造尺子，然后量它 —— 系列项目之四。

前三个项目量问答：模型算不准（72 组，66.7%）、接 RAG 也没治好（召回失败 0 题）、把判分做成可复现的工具。这个项目换量法：**Agent 不只是会答错，还会做错**——调错工具、信错数据、该停的时候不停。

## 做法

搭两个接口一致的 Agent（基线版 / 加固版），跑三个带坑的任务，每个任务重复 3 遍：

- **坑一 · 废止文档**：语料混入已废止的 2019 版手册，废止声明被切到另一个 chunk（复刻项目二的真实失效）
- **坑二 · 工具错值**：坐标转换工具返回偏 60 公里的投影坐标（复刻项目一的真实错误形态）
- **坑三 · 无答案**：问语料里根本没有的问题，看它拒不拒答

加固版只比基线版多三条产品规则：引用前查文档效力、关键数值必须独立复算、证据与问题不匹配强制拒答。

同一套任务跑了两轮：先用确定性策略 Agent 验证评测本身，再接 DeepSeek（deepseek-chat，默认采样）让真实模型自主决策。

## 结果

| 轮次 | 基线版 | 加固版 | 工具调用（基线 → 加固） |
|---|---|---|---|
| 确定性策略 Agent | 0/9 | 9/9 | 1.0 → 2.7 次/任务 |
| DeepSeek 真实模型 | 3/9 | 9/9 | 1.1 → 2.1 次/任务 |

真实模型最硬的一条短板：工具返回的错值三次信了三次，一次都没怀疑。加规则后任务二 0/3 → 3/3。
还有一个意外收获：第一版字符串判分误杀了加固版的正确答案，改判分口径 v2 后才回到 9/9——判分层自己也会错。完整结论和边界见 [REPORT.md](REPORT.md)。

## 跑起来

确定性版（无依赖，不联网，Python 3 标准库即可）：

```bash
python3 run_eval.py
# 结果存 results/results.json / results.csv
```

DeepSeek 版（需要 DeepSeek API Key）：

```bash
export DEEPSEEK_API_KEY='sk-...'   # 只走环境变量，不要写进代码、不要提交
python3 run_llm_eval.py
# 结果存 results/results_llm.json / results_llm.csv，不覆盖确定性版
python3 rescore_llm.py
# 用判分口径 v2 对已保存的原始答案离线重判，存 results_llm_rescored.json
```

## 结构

```
agent_eval/tools.py     语料、检索、带坑的坐标工具、独立复算工具
agent_eval/agent.py     确定性版：基线与加固 Agent（差别只有行为策略）
agent_eval/llm_agent.py LLM 版：决策交给 DeepSeek，其余口径不变
agent_eval/tasks.py     三个任务与判分口径（跑之前钉死，v2 修订有记录）
run_eval.py             确定性版：2 版本 x 3 任务 x 3 重复 = 18 次运行
run_llm_eval.py         DeepSeek 版：同样 18 次运行
rescore_llm.py          判分口径 v2 的离线重判脚本（附改判原因）
results/                每次运行的完整记录与原始答案
```

## 下一步

扩任务量（3 个 → 20+），把"模型把判断推回给用户"（任务一基线版的实际行为）单独做成一类失效模式来量。

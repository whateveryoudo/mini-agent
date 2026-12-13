# Agent 无框架实战学习计划（mini-agent）

> **给 IDE Agent 的上下文说明**：这份文档记录了我们在桌面端对齐好的学习背景、技术约束与两日实战计划。请阅读后直接引导我从 Day 1 开始搭建 `d:\speed-projects\mini-agent`（先向我确认交互方式选 **方式 A：纯终端 CLI** 还是 **方式 B：FastAPI SSE + 单文件 HTML**）。

---

## 1. 背景与目标

- **现有基础**：已有项目 `whateveryoudo/speed-agent-hub`（公司最新代码尚未推送，当前版本包含单会话流程、人物设定与流式返回）。
- **参考目标**：`xerrors/Yuxi`（企业级 Agent + RAG + 知识图谱平台），但**现阶段不直接上 LangChain / LangGraph 等重框架**。
- **当前策略**：在 `d:\speed-projects\mini-agent` 中用原生 SDK 手搓 Agent 核心引擎（约 300~500 行核心代码），彻底理解原理后再将经验/代码移植回 `speed-agent-hub`。

---

## 2. 技术约束与环境约定

- **运行环境**：Windows + Python 3.13
- **模型接口**：通义千问（阿里云百炼 DashScope OpenAI 兼容模式）
  - `base_url`: `https://dashscope.aliyuncs.com/compatible-mode/v1`
  - 默认模型：`qwen-plus` 或 `qwen-max`
  - 鉴权：从 `.env` 读取 `DASHSCOPE_API_KEY`（由用户自行填写，不要硬编码）
- **极简原则**：
  1. **不上 Agent 框架**：仅使用基础库（如 `openai`、`python-dotenv`、`pydantic`；若选方式 B 可加 `fastapi`、`uvicorn`）。
  2. **不上重型数据库**：会话历史、人物配置、Trace 日志使用本地 JSON / JSONL（或零配置 SQLite）。
  3. **不做复杂前端**：优先用终端 CLI（或极简 FastAPI SSE + 单文件 `index.html`）。

---

## 3. 总体学习路线（4 阶段）

1. **阶段 1：核心执行闭环（Single Agent Loop）** —— *当前起点*
   - 原生 Function Calling / Tool Use（自动生成工具 JSON Schema、解析 `tool_calls`、执行后回填 `role: "tool"` 的 `while` 循环）
   - 流式输出（`stream=True`）下的 `tool_calls` 分片拼接与结构化事件推送
2. **阶段 2：工程护栏与上下文工程（Context Engineering）**
   - 最大步数限制（`max_steps` 防死循环）、工具异常捕获并回传给模型自愈
   - 对话历史滑动窗口 / Token 控制 / 自动摘要压缩（Compaction）
3. **阶段 3：标准化协议与轻量检索（MCP & RAG）**
   - 极简本地知识库检索（切块 → Embedding → 余弦相似度，实现 Agentic RAG）
   - 接入 **MCP（Model Context Protocol）**，体验工具标准协议化热插拔（以及了解 `SKILL.md` 按需加载模式）
4. **阶段 4：多 Agent 协作与可观测性**
   - 主从拆解（Orchestrator-Subagent）与上下文交接（Handoff）
   - 完整 Trace 日志与评估，再回看 `xerrors/Yuxi` 等重型框架架构

---

## 4. 开源参考项目（无框架 / 轻量级）

- **极简原生必读**：
  - `anthropics/claude-cookbooks`（重点看 `patterns/agents/`：Prompt Chaining、Routing、Parallelization、Orchestrator-Subagents、Evaluator-Optimizer）
  - `The-Pocket/PocketFlow`（约 100 行零依赖核心，理解 Node + Flow + Shared Store）
  - `otsaloma/tinyagent`（约 300 行原生 Agent 循环与工具并行调用模板）
- **轻量进阶参考**：
  - `huggingface/smolagents`（CodeAgent 思路）
  - `openai/openai-agents-python`（Agent / Tools / Handoffs 原语）
  - `wanxingai/LightAgent`（无 LangChain 依赖，原生兼容 Qwen/DeepSeek 与 MCP）

---

## 5. 这两天实战任务清单（Day 1 & Day 2）

### Day 1：跑通原生 Tool Calling `while` 循环 + 流式状态输出
- [ ] **Step 1：初始化项目骨架**
  - 创建虚拟环境与 `.env.example`、`requirements.txt`
  - 封装支持 `qwen-plus` 普通调用与 `stream=True` 的 `LLMClient`
- [ ] **Step 2：实现轻量工具注册系统**
  - 基于 Python 函数类型注解 + docstring（或 Pydantic）自动生成 OpenAI `tools` JSON Schema
  - 实现 2~3 个本地工具（如 `get_current_time`、`read_file`、`calculate` 或简单网页/API 请求）
- [ ] **Step 3：跑通 Agent `while` 主循环**
  - 处理模型返回 `tool_calls` → 执行本地函数 → 追加 `role: "tool"` 消息 → 继续循环直到模型给出最终文本回复
- [ ] **Step 4：攻克“流式输出 + Tool Call”**
  - 正确拼接流式响应中的 `delta.tool_calls` 分片
  - 区分普通文本输出与工具调用状态提示（如 `正在调用工具: xxx`）

### Day 2：工程护栏 + 进阶模块（二选一）+ Trace 日志
- [ ] **Step 1：加上核心护栏**
  - `max_steps` 限制（如最多 8 步，超限强制收尾）
  - `try/except` 包裹工具执行，异常信息作为 tool result 返回给模型尝试自愈
  - 简单的上下文窗口裁剪或早期历史摘要压缩
- [ ] **Step 2：进阶扩展（二选一）**
  - **选项 A（极简 Agentic RAG）**：用百炼 Embedding API + 本地 JSON/Numpy 实现 Markdown 笔记检索工具，挂进工具循环
  - **选项 B（接入 MCP）**：用官方 `mcp` Python SDK 写一个极简本地 MCP Server，让自研 Agent 动态发现并调用它的工具
- [ ] **Step 3：加上极简 Trace 日志**
  - 将每次会话的每轮 `messages`、工具入参/出参、耗时和 Token 用量记录到本地 `.jsonl` 文件，便于排查问题

---

## 6. 建议目录结构（供参考）

```text
d:\speed-projects\mini-agent\
├── PLAN.md             # 本计划文档
├── .env.example        # DASHSCOPE_API_KEY 示例
├── requirements.txt    # 最小依赖
├── llm_client.py       # Qwen OpenAI 兼容客户端（流式/非流式）
├── tools.py            # 工具注册器与内置工具
├── agent.py            # 核心 while 循环、护栏与上下文管理
└── main.py             # CLI 入口（或 FastAPI SSE 入口）
```

from typing import Any, Iterator

from llm_client import LLMClient
from tools import registry

SYSTEM_PROMPT = "你是一个能提供帮助的AI助手,当前需要实时信息、精确计算或者读取文件时候，请优先调用工具获取结果后再回答"


def _safe_tail_start(non_system: list[dict[str, Any]], keep_count: int) -> int:
    """计算安全的切片起点，避免把 assistant(tool_calls) 和 role='tool' 从中间拆散。"""
    start = max(0, len(non_system) - keep_count)
    while start > 0 and non_system[start].get("role") == "tool":
        start -= 1
    return start


def _summarize_history(
    client: LLMClient,
    old_messages: list[dict[str, Any]],
    model: str | None = None,
) -> str | None:
    """调用模型将早期对话压缩为简短的交接摘要（类似 Claude Code 的 /compact）。"""
    lines: list[str] = []
    for msg in old_messages:
        role = msg.get("role", "unknown")
        content = str(msg.get("content") or "").strip()
        if msg.get("tool_calls"):
            names = [tc.get("function", {}).get("name", "") for tc in msg["tool_calls"]]
            lines.append(f"[{role}] 调用工具: {', '.join(names)}")
        elif content:
            lines.append(f"[{role}] {content[:500]}")

    if not lines:
        return None

    prompt = (
        "请将以下早期对话历史浓缩成一段简洁的交接摘要（200字以内）："
        "保留用户的核心目标、已确认的约束、关键结论和涉及的文件名，省略寒暄和过程细节。\n\n"
        + "\n".join(lines)
    )
    try:
        resp = client.chat(
            messages=[{"role": "user", "content": prompt}],
            model=model,
            temperature=0.2,
        )
        return (resp.choices[0].message.content or "").strip() or None
    except Exception:
        return None


def prepare_context(
    messages: list[dict[str, Any]],
    client: LLMClient | None = None,
    model: str | None = None,
    max_messages: int = 12,
    keep_recent_tools: int = 4,
    compact_threshold: int = 16,
    last_prompt_tokens: int = 0,
    token_threshold: int = 12000,
) -> list[dict[str, Any]]:
    """三层上下文工程：1) 旧工具结果折叠；2) 超阈值自动摘要压缩；3) 安全滑动窗口兜底。"""
    system_msgs = [dict(m) for m in messages if m.get("role") == "system"]
    non_system = [dict(m) for m in messages if m.get("role") != "system"]

    # 第 2 层：折叠旧工具原始输出（零成本，倒数 keep_recent_tools 条之外的 role="tool"）
    cutoff = max(0, len(non_system) - keep_recent_tools)
    for idx in range(cutoff):
        if non_system[idx].get("role") == "tool":
            non_system[idx]["content"] = "[历史工具返回已省略]"

    # 第 3 层：当消息数或 Token 超过阈值时，对早期对话做 Compact 摘要压缩
    need_compact = (
        client is not None
        and len(non_system) > 6
        and (len(non_system) > compact_threshold or last_prompt_tokens > token_threshold)
    )
    if need_compact:
        keep_recent = min(6, max(2, max_messages - len(system_msgs)))
        split_idx = _safe_tail_start(non_system, keep_recent)
        if split_idx > 0:
            summary = _summarize_history(client, non_system[:split_idx], model=model)
            if summary:
                system_msgs.append(
                    {"role": "system", "content": f"【此前对话摘要】\n{summary}"}
                )
                non_system = non_system[split_idx:]

    # 第 1 层：安全滑动窗口兜底裁剪
    keep_count = max(1, max_messages - len(system_msgs))
    if len(non_system) > keep_count:
        start = _safe_tail_start(non_system, keep_count)
        non_system = non_system[start:]

    return system_msgs + non_system

def run_agent(user_input: str, llm: LLMClient | None = None, max_steps = 8) -> str:
    """单轮运行Agent主循环(非流式版)"""
    client = llm or LLMClient()
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_input}
    ]
    for step in range(1, max_steps + 1):
        print(f"\nStep {step}正在请求大模型...")
        context = prepare_context(messages, client=client)
        response = client.chat(messages=context, tools=registry.schemas)
        msg = response.choices[0].message

        if not msg.tool_calls:
            return msg.content or ""
        
        messages.append({
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [tc.model_dump() for tc in msg.tool_calls]
        })

        # 执行函数
        for tc in msg.tool_calls:
            if tc.type != "function":
                continue
            tool_name = tc.function.name
            tool_args = tc.function.arguments
            print(f" -> 调用工具：{tool_name}({tool_args})")

            try:
                result = registry.execute(tool_name, tool_args)

            except Exception as exc:
                result = f"工具执行出错:{exc}"

            print(f"<- 工具返回：{result[:120]}")

            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": result
        })
    return "已达到最大步数，任务强制结束"

def run_agent_stream(
    messages: list[dict[str, Any]],
    llm: LLMClient | None = None,
    model: str | None = None,
    max_steps: int = 8,
) -> Iterator[dict[str, Any]]:
    """流式的Agent主循环：逐个yield 结构化事件"""
    client = llm or LLMClient()
    history = list(messages)  # 复制一份防止直接修改外部传入的列表
    last_prompt_tokens = 0

    for _step in range(1, max_steps + 1):
        content_parts: list[str] = []
        tool_calls_map: dict[int, dict[str, Any]] = {}
        context = prepare_context(
            history,
            client=client,
            model=model,
            last_prompt_tokens=last_prompt_tokens,
        )

        for chunk in client.stream_chat(messages=context, model=model, tools=registry.schemas):
            if chunk.usage:
                last_prompt_tokens = chunk.usage.prompt_tokens
                yield {
                    "type": "usage",
                    "prompt_tokens": chunk.usage.prompt_tokens,
                    "completion_tokens": chunk.usage.completion_tokens,
                    "total_tokens": chunk.usage.total_tokens,
                }

            if not chunk.choices:
                continue

            delta = chunk.choices[0].delta
            if delta and delta.content:
                content_parts.append(delta.content)
                yield {
                    "type": "text",
                    "content": delta.content
                }
            if delta and delta.tool_calls:
                for tc_delta in delta.tool_calls:
                    idx = tc_delta.index
                    if idx not in tool_calls_map:
                        tool_calls_map[idx] = {
                            "id": "",
                            "type": "function",
                            "function": {"name": "", "arguments": ""}
                        }        
                    if tc_delta.id:
                        tool_calls_map[idx]["id"] = tc_delta.id
                    if tc_delta.function:
                        if tc_delta.function.name:
                            tool_calls_map[idx]["function"]["name"] += tc_delta.function.name
                        if tc_delta.function.arguments:
                            tool_calls_map[idx]["function"]["arguments"] += tc_delta.function.arguments

        if not tool_calls_map:
            yield {"type": "done"}
            return

        tool_calls = [tool_calls_map[i] for i in sorted(tool_calls_map)]
        history.append({
            "role": "assistant",
            "content": "".join(content_parts),
            "tool_calls": tool_calls
        })   

        for tc in tool_calls:
            tool_name = tc["function"]["name"]
            tool_args = tc["function"]["arguments"]
            yield {"type": "tool_call", "name": tool_name, "arguments": tool_args}
            try:
                result = registry.execute(tool_name, tool_args)
            except Exception as exc:
                result = f"工具执行出错: {exc}"

            yield {"type": "tool_result", "name": tool_name, "result": result}

            history.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": result,
            })

    yield {"type": "text", "content": "\n已达到最大思考步数，任务强制结束"}
    yield {"type": "done"}                         

if __name__ == "__main__":
    question = "现在几点了？另外帮我算下 (125 + 375) * 24 的值"
    print("用户提问")
    answer = run_agent(question)
    print("\n=== 最终回答 ===")
    print(answer)
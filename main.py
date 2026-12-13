import json
from pathlib import Path
from typing import Any, Iterator
from agent import run_agent_stream
import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from llm_client import LLMClient

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="mini-agent")
llm = LLMClient()


class ChatRequest(BaseModel):
    messages: list[dict[str, Any]]
    model: str | None = None


def format_sse(data: dict[str, Any]) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.get("/")
def index() -> FileResponse:
    return FileResponse(BASE_DIR / "index.html")


@app.get("/api/health")
def health() -> dict[str, Any]:
    configured = bool(llm.api_key and llm.api_key != "your_dashscope_api_key_here")
    return {
        "status": "ok",
        "model": llm.model,
        "api_key_configured": configured,
    }


@app.post("/api/chat")
def chat_sse(req: ChatRequest) -> StreamingResponse:
    def event_stream() -> Iterator[str]:
        # 修改为agent调用
        try: 
            for event in run_agent_stream(
                messages=req.messages, llm=llm,model=req.model
            ):
                yield format_sse(event)
        except Exception as exc:
            yield format_sse({"type": "error", "message": str(exc)})
    # def event_stream() -> Iterator[str]:
    #     try:
    #         for chunk in llm.stream_chat(messages=req.messages, model=req.model):
    #             if chunk.choices:
    #                 delta = chunk.choices[0].delta
    #                 if delta and delta.content:
    #                     yield format_sse({"type": "text", "content": delta.content})
    #             if chunk.usage:
    #                 yield format_sse(
    #                     {
    #                         "type": "usage",
    #                         "prompt_tokens": chunk.usage.prompt_tokens,
    #                         "completion_tokens": chunk.usage.completion_tokens,
    #                         "total_tokens": chunk.usage.total_tokens,
    #                     }
    #                 )
    #         yield format_sse({"type": "done"})
    #     except Exception as exc:
    #         yield format_sse({"type": "error", "message": str(exc)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )
            


if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)

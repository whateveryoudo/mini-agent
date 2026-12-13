from atexit import register
import inspect
import operator
import ast
import json
from typing import Any, Callable, get_type_hints
from datetime import datetime
from pathlib  import Path
from httpx2._transports import base
from pydantic_core.core_schema import JsonType

PYTHON_TYPE_TO_JSON = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean"
}

class ToolRegistry:
    """简易的工具注册器:自动从函数签名和docstring生成OpenAI tools Schema"""
    def __init__(self) -> None:
        self._tools: dict[str, Callable[...,Any]] = {}
        self._schemas : list[dict[str,Any]] = []

    def register(self, func: Callable[...,Any]) -> Callable[...,Any]:
        """装饰器:注册工具并生产对于的JSON Schema"""
        sig = inspect.signature(func)
        type_hints = get_type_hints(func)
        doc = inspect.getdoc(func) or f"调用{func.__name__}"
        
        properties: dict[str,Any] = {}
        required:list[str] = []

        for name, param in sig.parameters.items():
            py_type = type_hints.get(name, str)
            json_type = PYTHON_TYPE_TO_JSON.get(py_type, "string")
            prop: dict[str, Any] = {"type": json_type}

            if param.default is inspect.Parameter.empty:
                required.append(name)
            else:
                prop["default"] = param.default

            properties[name] = prop

        schema = {
            "type": "function",
            "function": {
                "name": func.__name__,
                "description":doc,
                "parameters": {
                    "type": "object",
                    "properties" : properties,
                    "required": required
                }
            }
        }
        self._schemas.append(schema)
        self._tools[func.__name__] = func            

        return func    

    @property
    def schemas(self) -> list[dict[str,Any]]:
        """返回内部的_schemas列表"""
        return self._schemas

    def execute(self, name: str, arguments: str | dict[str, Any]) -> str:
        """根据工具名和参数执行本地函数，统一返回字符串结果"""
        func = self._tools.get(name)
        if func is None:
            return f"错误：未找到‘{name}’的工具"
        if isinstance(arguments, str):
            kwargs = json.loads(arguments) if arguments.strip() else {}
        else:
            kwargs = arguments
        result = func(**kwargs)
        return result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)


registry = ToolRegistry()
@registry.register
def get_current_time() -> str:
    """获取当前本地日期和时间"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.USub: operator.neg
}


def _eval_ast(node: ast.AST) -> float | int:
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
        return node.value

    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
        return _SAFE_OPS[type(node.op)](_eval_ast(node.left), _eval_ast(node.right))

    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
        return _SAFE_OPS[type(node.op)](_eval_ast(node.operand))
    raise ValueError("不支持的表达式") 

@registry.register
def calculate(expression:str) -> str:
    """安全计算数学表达式"""
    tree = ast.parse(expression, mode = "eval")
    result = _eval_ast(tree.body)
    return str(result)

@registry.register
def read_file(path: str, max_chars: int = 2000) -> str:
    """读取当前项目目录下的文本文件内容，path为相对和绝对路径，max_chars为最大读取字符数"""
    base_dir = Path(__file__).resolve().parent
    target = (base_dir / path).resolve()

    if not target.is_relative_to(base_dir):
        return "错误：仅允许读取当前项目目录内的文件"
    if not target.is_file():
        return f"错误：文件不存在->{path}"

    content = target.read_text(encoding="utf-8")
    if len(content) > max_chars:
        return content[:max_chars] + f"\n...(已阶段，共{len(content)}字符)"
    return content

if __name__ == "__main__":
    print("===自动生成Tools Schema===")
    print(json.dumps(registry.schemas, ensure_ascii=False, indent=2))
    print("\n===测试执行工具===")
    print("时间：", registry.execute("get_current_time", "{}"))
    print("计算：", registry.execute("calculate", '{"expression": "(12 + 8) * 3"}'))
    print("读取测试文件：", registry.execute("read_file", '{"path": "./测试文本读取"}'))


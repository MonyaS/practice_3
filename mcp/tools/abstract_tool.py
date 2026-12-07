from __future__ import annotations

import inspect
from abc import ABC
from collections.abc import Callable
from functools import wraps
from pathlib import Path
from typing import Annotated, Any, TypeVar

from pydantic import BaseModel

from logger import logger
from performance import monitor_async_performance
from utils import format_error_response

TArgs = TypeVar("TArgs", bound=BaseModel)

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts" / "tools"


def load_description(tool_name: str) -> str:
    """Read prompts/tools/<tool_name>.md and return the text without its front-matter.

    Raises FileNotFoundError when the prompt file does not exist.
    """
    with open(PROMPTS_DIR / f"{tool_name}.md", "r", encoding="utf-8") as f:
        text = f.read()
    if text.startswith("---"):
        # "---\n<front-matter>\n---\n<description>"
        parts = text.split("---", 2)
        if len(parts) == 3:
            text = parts[2]
    return text.strip()


def catch_tool_errors(func: Callable) -> Callable:
    """Turn any exception into an error string instead of failing the MCP call.

    A raised exception reaches the client as a transport-level error the model
    cannot act on. The formatted string keeps the LLM in the conversation and
    matches what the function-based tools already return.
    """

    @wraps(func)
    async def wrapper(self: AbstractTool, args: TArgs) -> Any:
        try:
            return await func(self, args)
        except Exception as e:  # noqa: BLE001 - tool errors are returned as text
            logger.error(f"Error {self.name}: {e}")
            error_response = format_error_response(
                error=e,
                function_name=self.name,
                function_params=args.model_dump(exclude_none=True),
            )
            return str(error_response)

    return wrapper


def flatten_tool_args(run_tool: Callable) -> Callable:
    """Expose the input model's fields as the tool's own parameters.

    MCPServer builds the schema from the signature, so `run_tool(args: Model)`
    publishes `{"args": {...}}`. Models call such tools flat on the first try,
    get a validation error on `args`, and only succeed on the retry. Rewriting
    the signature to the model's fields removes that wasted round trip.
    """
    signature = inspect.signature(run_tool, eval_str=True)
    model = signature.parameters["args"].annotation
    if not (isinstance(model, type) and issubclass(model, BaseModel)):
        return run_tool

    @wraps(run_tool)
    async def wrapper(**kwargs: Any) -> Any:
        return await run_tool(model(**kwargs))

    wrapper.__signature__ = signature.replace(  # type: ignore[attr-defined]
        parameters=[
            inspect.Parameter(
                name,
                inspect.Parameter.KEYWORD_ONLY,
                annotation=Annotated[field.annotation, field],
                default=(
                    inspect.Parameter.empty if field.is_required() else field.default
                ),
            )
            for name, field in model.model_fields.items()
        ]
    )
    return wrapper


class AbstractTool(ABC):
    """
    Base for class-based MCP tools. The description comes from
    prompts/tools/<name>.md (see `load_description`).
    """

    # Name for the tool inside mcp
    name: str

    @monitor_async_performance
    @catch_tool_errors
    async def run_tool(self, args: TArgs) -> Any:
        """
        Method for run the tool.

        Args:
            args: Validated input model for the tool.

        Returns:

        """
        raise NotImplementedError

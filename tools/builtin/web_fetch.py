import re
from tools.base import Tool, ToolKind, ToolInvocation, ToolResult
from pydantic import BaseModel, Field
import os
from utils.paths import resolve_path, is_binary_file
from pathlib import Path
from ddgs import DDGS
import httpx


class WebFetchParams(BaseModel):
    url: str = Field(..., description = 'URL to fetch (must be http://)')
    timeout: str = Field(
        30,
        ge = 5,
        le = 120,
        description= "Request timeout in seconds (default: 120)", 
    )

class WebFecthTool(Tool):
    name = "web_fetch"
    description = "Fetch content from a URL. Returns the response body as text"
    kind = ToolKind.NETWORK
    schema = WebFetchParams

    async def execute(self, invocation: ToolInvocation) -> ToolResult:
        params = WebFetchParams(**invocation.params)

        parsed = urlparse(params.url)
        if not parsed.scheme or parsed.scheme not in ("http", "https"):
            return ToolResult.error_result(f"url must be http:// or https://")
        
        try:
            async with httpx.AsyncClient(
                timeout = httpx.Timeout(params.timeout),
                follow_redirects = True,
            ) as client:
                response = await client.get(params.url)
                response.raise_for_status()
        
        except httpx.HTTPStatusError as e:
            return ToolResult.error_result(
                f"HTTP {e.response.status_code}: {e.response.reason_phrase}", 
            )

        except Exception as e:
            return ToolResult.error_result(f"Request failed: {e}")

        if len(text) > 100*1024:
            text = text[: 100*1024] + "\n... [content truncated]"

        return ToolResult.success_result(
            text,
            metadata={
            "status_code": response.status_code,
            "context_length": len(response.content),
            }, 
        )



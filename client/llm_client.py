import asyncio
from typing import Any, AsyncGenerator
from openai import AsyncOpenAI, APIConnectionError, APIError, RateLimitError

from client.response import (
    StreamEventType,
    StreamEvent,
    TextDelta, 
    TokenUsage,
    ToolCall,
    ToolCallDelta,
    parse_tool_call_arguments,
)
from config.config import Config

class LLMClient:
    def __init__(self, config: Config) -> None:
        self._client: AsyncOpenAI | None = None
        self._max_retries = 3
        self.config = config

    def get_client(self) -> AsyncOpenAI:
        if self._client is None:
            self._client = AsyncOpenAI(
                api_key = self.config.api_key,
                base_url= self.config.base_url,
            )
        return self._client

    async def close(self) -> None:
        if self._client:
            await self._client.close()
            self._client = None

    def _build_tools(self, tools: list[dict[str, Any]]):
        return [
            {
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool.get("description", ""),
                    "parameters": tool.get(
                        "parameters",
                        {
                            "type": "object",
                            "properties": {}
                        },
                    ),
                },
            }
            for tool in tools
        ]

    async def chat_completion(
            self, 
            messages: list[dict[str, Any]],
            tools: list[dict[str, Any]] | None = None,
            stream: bool = True
            ) -> AsyncGenerator[StreamEvent, None]:

            client = self.get_client()
            
            kwargs = {
                "model": self.config.model_name,
                "messages": messages,
                "temperature": self.config.temperature,
                "max_completion_tokens": self.config.model.max_output_tokens,
                "stream": stream,
            }

            if tools:
                kwargs['tools'] = self._build_tools(tools)
                kwargs["tool_choice"] = "auto"

            for attempt in range(self._max_retries + 1):
                try:
                    if stream:
                        async for event in self._stream_response(client, kwargs):
                            yield event
                    else:
                        async for event in self._non_stream_response(client, kwargs):
                            yield event
                    return   

                except APIConnectionError as e:
                    if attempt < self._max_retries:
                        wait_time = 2**attempt
                        await asyncio.sleep(wait_time)
                    else:
                        yield StreamEvent(
                            type=StreamEventType.ERROR,
                            error=f"Could not connect to the API after {self._max_retries} retries: {e}",
                        )
                        return
                
                except RateLimitError as e:
                    if attempt < self._max_retries:
                        wait_time = 2**attempt
                        await asyncio.sleep(wait_time)
                    else:
                        yield StreamEvent(
                            type=StreamEventType.ERROR,
                            error=f"Rate limit exceeded after {self._max_retries} retries: {str(e)}"
                        )
                        return
                    
                except APIError as e:
                    details = [f"API request failed: {e}"]
                    status_code = getattr(e, "status_code", None)
                    request_id = getattr(e, "request_id", None)

                    if status_code is not None:
                        details.append(f"HTTP status: {status_code}")
                    if request_id:
                        details.append(f"Request ID: {request_id}")

                    yield StreamEvent(
                        type=StreamEventType.ERROR,
                        error="; ".join(details),
                    )
                    return 
                

    
    async def _stream_response(
              self, 
              client: AsyncOpenAI, 
              kwargs: dict[str, Any]
        )-> AsyncGenerator[StreamEvent, None]:
        
        response = await client.chat.completions.create(**kwargs)

        finish_reason: str | None = None
        usage: TokenUsage | None = None
        tool_calls: dict[int, dict[str, Any]] = {}

        async for chunk in response:
            if hasattr(chunk, "usage") and chunk.usage:
                usage = TokenUsage(
                    prompt_tokens=chunk.usage.prompt_tokens,
                    completion_tokens=chunk.usage.completion_tokens,
                    total_tokens=chunk.usage.total_tokens,
                    cached_tokens=(
                        (chunk.usage.prompt_tokens_details.cached_tokens or 0)
                        if chunk.usage.prompt_tokens_details
                        else 0
                    ),
                )
            if not chunk.choices:
                continue
            choice = chunk.choices[0]
            delta = choice.delta

            if choice.finish_reason:
                finish_reason = choice.finish_reason

            if delta.content:
                yield StreamEvent(
                    type=StreamEventType.TEXT_DELTA,
                    text_delta=TextDelta(content=delta.content),
                    usage=usage)
            if delta.tool_calls:
                for tool_call_delta in delta.tool_calls:
                    idx = tool_call_delta.index

                    if idx not in tool_calls:
                        tool_calls[idx] = {
                            'id': tool_call_delta.id or "",
                            'name': '',
                            'arguments': ''
                        }

                    if tool_call_delta.function:
                        if tool_call_delta.function.name:
                            tool_calls[idx]['name'] = tool_call_delta.function.name
                            yield StreamEvent(
                                type=StreamEventType.TOOL_CALL_START,
                                tool_call_delta = ToolCallDelta(
                                    call_id=tool_calls[idx]['id'],
                                    name = tool_call_delta.function.name,
                                ),
                            )

                        if tool_call_delta.function.arguments:
                            tool_calls[idx]['arguments'] += tool_call_delta.function.arguments
                            yield StreamEvent(
                                type=StreamEventType.TOOL_CALL_DELTA,
                                tool_call_delta=ToolCallDelta(
                                    call_id=tool_calls[idx]["id"],
                                    name = tool_call_delta.function.name,
                                    arguments_delta = tool_call_delta.function.arguments,
                                ),
                            )
        for idx, tc in tool_calls.items():
            yield StreamEvent(
                type=StreamEventType.TOOL_CALL_COMPLETE,
                tool_call = ToolCall(
                    call_id=tc['id'],
                    name=tc['name'],
                    arguments= parse_tool_call_arguments(tc["arguments"]), 
                ), 
            )

        yield StreamEvent(
            type=StreamEventType.MESSAGE_COMPLETE,
            finish_reason= finish_reason,
            usage=usage, 

        )

    async def _non_stream_response(
            self, 
            client: AsyncOpenAI, 
            kwargs: dict[str, Any],
    ) -> AsyncGenerator[StreamEvent, None]:
        response = await client.chat.completions.create(**kwargs)
        choice = response.choices[0]
        message = choice.message

        text_delta = None

        if message.content:
            text_delta = TextDelta(content=message.content)
            yield StreamEvent(
                type=StreamEventType.TEXT_DELTA,
                text_delta=text_delta,
            )

        tool_calls: list[ToolCall] = []
        if message.tool_calls:
            for tc in message.tool_calls:
                tool_calls.append(
                    ToolCall(
                        call_id=tc.id,
                        name=tc.function.name,
                        arguments=parse_tool_call_arguments(tc.function.arguments)
                    )
                )

        for tool_call in tool_calls:
            yield StreamEvent(
                type=StreamEventType.TOOL_CALL_COMPLETE,
                tool_call=tool_call,
            )
                
        usage = None

        if response.usage:
            usage = TokenUsage(
                prompt_tokens=response.usage.prompt_tokens,
                completion_tokens=response.usage.completion_tokens,
                total_tokens=response.usage.total_tokens,
                cached_tokens=(
                    (response.usage.prompt_tokens_details.cached_tokens or 0)
                    if response.usage.prompt_tokens_details
                    else 0
                ),
            )
        yield StreamEvent(
                type=StreamEventType.MESSAGE_COMPLETE,
                text_delta=text_delta,
                finish_reason=choice.finish_reason,
                usage=usage
        )




            

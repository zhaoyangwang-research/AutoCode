from config.config import Config, HookConfig, HookTrigger
import asyncio
import json
import os
import shlex
import signal 
import sys
import tempfile
from typing import Any
from tools.base import ToolResult


class HookSystem:
    def __init__(self, config: Config):
        self.config = config
        self.hooks: list[HookConfig] = []

        if self.config.hooks_enabled:
            self.hooks = [hook for hook in self.config.hooks if hook.enabled]

    async def _run_hook(self, hook: HookConfig, env: dict[str, str])-> None:

        try:
            if hook.command:
                await self._run_command(hook.command, hook.timeout_sec, env)
            else:
                with tempfile.NamedTemporaryFile(mode='w', suffix='.sh', delete=False) as f:
                    f.write("#!/bin/bash\n")
                    f.write(hook.script)
                    f.flush()
                    script_path = f.name
                    try:
                        os.chmod(script_path, 0o755)
                        # Run the generated script through Bash explicitly. This
                        # avoids relying on the temporary file's executable
                        # format being recognized by the platform shell.
                        await self._run_command(
                            f"bash {shlex.quote(script_path)}",
                            hook.timeout_sec,
                            env,
                        )
                    finally:
                        os.unlink(script_path)
        except Exception as e:
            print(e)

    async def _run_command(
            self, 
            command: str, 
            timeout: float,
            env: dict[str, str] 
        ) -> None:
        process = await asyncio.create_subprocess_shell(
            command,
            stdout = asyncio.subprocess.PIPE,
            stderr = asyncio.subprocess.PIPE,
            cwd = self.config.cwd,
            env = env,
            start_new_session = True,
            )

        try:
            _, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            if sys.platform != "win32":
                os.killpg(os.getpgid(process.pid), signal.SIGKILL)
            else:
                process.kill()
            await process.wait()
            raise TimeoutError(f"Hook timed out after {timeout} seconds")

        if process.returncode:
            error_text = stderr.decode(errors="replace").strip()
            raise RuntimeError(
                f"Hook command exited with status {process.returncode}"
                + (f": {error_text}" if error_text else "")
            )

    def _build_env(
            self,
            trigger: HookTrigger, 
            tool_name: str | None = None,
            user_message: str | None = None,
            error: Exception | None = None,
        ) -> dict[str, str]:

        env = os.environ.copy()
        env['AI_AGENT_TRIGGER'] = trigger.value
        env['AI_AGENT_CWD'] = str(self.config.cwd)

        if tool_name:
            env["AI_AGENT_TOOL_NAME"] = tool_name
        if user_message:
            env["AI_AGENT_USER_MESSAGE"] = user_message
        if error:
            env["AI_AGENT_ERROR"] = str(error)
        return env

    async def trigger_before_agent(self, user_message: str) -> None:
        
        env = self._build_env(HookTrigger.Before_Agent, user_message = user_message)
        
        for hook in self.hooks:
            if hook.trigger == HookTrigger.Before_Agent:
                await self._run_hook(hook, env)

    async def trigger_after_agent(
            self, 
            user_message: str, 
            agent_response: str,
        ) -> None:
    
        env = self._build_env(HookTrigger.After_Agent, user_message = user_message)
        env["AI_AGENT_RESPONSE"] = agent_response
        
        for hook in self.hooks:
            if hook.trigger == HookTrigger.After_Agent:
                await self._run_hook(hook, env)

    async def trigger_before_tool(
            self, 
            tool_name: str, 
            tool_params: dict[str, Any]
        ) -> None:
    
        env = self._build_env(HookTrigger.Before_Tool, tool_name = tool_name)
        env["AI_AGENT_TOOL_PARAMS"] = json.dumps(tool_params)

 
        for hook in self.hooks:
            if hook.trigger == HookTrigger.Before_Tool:
                await self._run_hook(hook, env)

    async def trigger_after_tool(
            self, 
            tool_name: str, 
            tool_params: dict[str, Any],
            tool_result: ToolResult,
        ) -> None:
    
        env = self._build_env(HookTrigger.After_Tool,  tool_name = tool_name)
        env["AI_AGENT_TOOL_PARAMS"] = json.dumps(tool_params)
        env["AI_AGENT_TOOL_RESULT"] = tool_result.to_model_output()


        for hook in self.hooks:
            if hook.trigger == HookTrigger.After_Tool:
                await self._run_hook(hook, env)

    async def trigger_on_error(
            self, 
            error: Exception
        ) -> None:

        env = self._build_env(HookTrigger.On_Error,  error = error)

        for hook in self.hooks:
            if hook.trigger == HookTrigger.On_Error:
                await self._run_hook(hook, env)






        


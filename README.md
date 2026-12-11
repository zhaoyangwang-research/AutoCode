# AutoCode

**AutoCode is an open-source mini SWE agent that works with you in the terminal.** Give it a software task in plain language, and it can explore a codebase, make changes, and run commands using a configurable language model and toolset.

## What AutoCode can do

- Read, search, and navigate project files.
- Create and edit files, and run shell commands in the configured working directory.
- Use web search and fetching tools, along with built-in memory and task tracking.
- Delegate focused tasks to specialized subagents.
- Connect to tools from configured Model Context Protocol (MCP) servers and load project-specific tools.
- Manage long conversations with context compression and detect repetitive tool-use loops.

AutoCode streams responses and displays tool activity in its terminal interface. Configurable approval policies let you require confirmation for actions such as file changes and command execution.

## How it works

AutoCode runs an agent loop: it sends the conversation and available tool descriptions to a language model, receives a response or a tool request, runs approved tools, and shares their results with the model. This continues until the task is complete or the configured turn limit is reached.

The project is organized into components for the agent and sessions, language-model client, tools, context and memory, configuration, safety and approvals, optional hooks, and terminal UI. Built-in tools, project tools, subagents, and MCP integrations use the same tool workflow.

## Configuration

AutoCode reads model and agent settings from configuration and requires an `API_KEY` environment variable. Set `BASE_URL` when using an API-compatible endpoint. Project-specific settings and instructions can be placed under `.ai-agent/`. The selected working directory determines which project AutoCode can access.

AutoCode is licensed under the MIT License.

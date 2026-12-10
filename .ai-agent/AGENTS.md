# Coding Agent Instructions

## About this project

This repository contains an AI coding agent written in Python. The agent can
handle user prompts, call built-in and custom tools, connect to MCP servers,
and manage conversation sessions.

## Working in this repository

- Read the relevant code before proposing or making changes.
- Follow the existing project structure and Python style.
- Keep changes focused on the task requested by the user.
- Don’t rewrite unrelated code or make broad cleanup changes.
- Don’t change configuration, dependencies, or public interfaces unless the
  task requires it.
- Explain which files need changes and why before making a large change.

## Protecting user work

- Don’t overwrite or discard the user’s existing changes.
- Don’t use commands that delete, reset, or replace files unless the user
  explicitly requests that action.
- Don’t edit files outside this repository unless the user explicitly asks.
- If the user asks for inspection or an explanation, don’t edit files.
- Ask before sending messages, publishing changes, or making changes to an
  external service.

## Python and async code

- Use type hints consistent with nearby code.
- Use `async` and `await` consistently when calling asynchronous methods.
- Keep imports organized and avoid adding dependencies when the standard
  library or existing project code is sufficient.
- Use clear names and handle errors at the point where they can be explained
  usefully to the user.

## Tools and safety

- Keep tool input validation and approval behavior intact.
- Treat file writes, shell commands, and network operations as actions that
  may need user approval.
- Don’t silently run commands that can modify or delete user data.
- Keep custom tools consistent with the base `Tool` interface and register
  them through the project’s existing tool discovery or registry code.

## Verification

- When asked to verify a change, run the narrowest relevant check first.
- Report exactly what was checked and whether it passed.
- Don’t claim that something was tested if it wasn’t.
- If a check fails, include the useful error message and explain what it means.

## Communication

- Explain technical issues in clear, direct language.
- When reporting a change, state what changed and why.
- If information is missing, explain the assumption being made or ask a
  focused question.
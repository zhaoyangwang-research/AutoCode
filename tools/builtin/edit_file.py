"""Tool for creating a file or replacing an exact string in an existing file."""

from pathlib import Path

from pydantic import BaseModel, Field

from tools.base import (
    FileDiff,
    Tool,
    ToolConfirmation,
    ToolInvocation,
    ToolKind,
    ToolResult,
)
from utils.paths import ensure_parent_directory, resolve_path


class EditParams(BaseModel):
    path: str = Field(
        ...,
        description="Path to the file to edit (relative to the working directory or absolute).",
    )
    old_string: str = Field(
        "",
        description=(
            "Exact text to find, including whitespace and indentation. Leave empty "
            "only when creating a new file."
        ),
    )
    new_string: str = Field(
        ...,
        description="Replacement text. May be empty to delete the matched text.",
    )
    replace_all: bool = Field(
        False,
        description="Replace every occurrence instead of requiring exactly one match.",
    )


class EditTool(Tool):
    name = "edit"
    description = (
        "Replace an exact string in a file. The string must occur exactly once unless "
        "replace_all is true. Leave old_string empty to create a missing file."
    )
    kind = ToolKind.WRITE
    schema = EditParams

    def _prepare_edit(
        self, invocation: ToolInvocation
    ) -> tuple[EditParams, Path, str, str, int, bool] | ToolResult:
        """Validate the request and calculate the exact content that would be written."""
        params = EditParams(**invocation.params)
        path = resolve_path(invocation.cwd, params.path)

        try:
            exists = path.exists()
            if not exists:
                if params.old_string:
                    return ToolResult.error_result(
                        f"File does not exist: {path}. Use an empty old_string to create it."
                    )
                return params, path, "", params.new_string, 1, True

            if not path.is_file():
                return ToolResult.error_result(f"Path is not a file: {path}")

            old_content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            return ToolResult.error_result(f"Could not read {path}: {exc}")

        if not params.old_string:
            return ToolResult.error_result(
                "old_string is empty but the file already exists. Provide text to replace."
            )

        count = old_content.count(params.old_string)
        if count == 0:
            return self._no_match_error(params.old_string, old_content, path)
        if count > 1 and not params.replace_all:
            return ToolResult.error_result(
                f"old_string occurs {count} times in {path}. Add context to make it unique "
                "or set replace_all=true.",
                metadata={"occurrence_count": count},
            )

        replace_count = count if params.replace_all else 1
        new_content = old_content.replace(
            params.old_string, params.new_string, -1 if params.replace_all else 1
        )
        if new_content == old_content:
            return ToolResult.error_result("No change made: old_string equals new_string.")

        return params, path, old_content, new_content, replace_count, False

    async def get_confirmation(
        self, invocation: ToolInvocation
    ) -> ToolConfirmation | None:
        prepared = self._prepare_edit(invocation)
        if isinstance(prepared, ToolResult):
            return None

        _, path, old_content, new_content, _, is_new_file = prepared
        return ToolConfirmation(
            tool_name=self.name,
            params=invocation.params,
            description=f"Create file: {path}" if is_new_file else f"Edit file: {path}",
            diff=FileDiff(
                path=path,
                old_content=old_content,
                new_content=new_content,
                is_new_file=is_new_file,
                is_deletion=False,
            ),
            affected_paths=[path],
        )

    async def execute(self, invocation: ToolInvocation) -> ToolResult:
        prepared = self._prepare_edit(invocation)
        if isinstance(prepared, ToolResult):
            return prepared

        _, path, old_content, new_content, replace_count, is_new_file = prepared
        try:
            if is_new_file:
                ensure_parent_directory(path)
            path.write_text(new_content, encoding="utf-8")
        except OSError as exc:
            return ToolResult.error_result(f"Failed to write {path}: {exc}")

        line_diff = len(new_content.splitlines()) - len(old_content.splitlines())
        if is_new_file:
            message = f"Created {path} ({len(new_content.splitlines())} lines)"
        else:
            message = f"Edited {path}: replaced {replace_count} occurrence(s)"
            if line_diff:
                message += f" ({line_diff:+d} lines)"

        return ToolResult.success_result(
            message,
            diff=FileDiff(
                path=path,
                old_content=old_content,
                new_content=new_content,
                is_new_file=is_new_file,
                is_deletion=False,
            ),
            metadata={
                "path": str(path),
                "is_new_file": is_new_file,
                "replace_count": replace_count,
                "line_diff": line_diff,
            },
        )

    def _no_match_error(self, old_string: str, content: str, path: Path) -> ToolResult:
        lines = content.splitlines()
        first_term = old_string.split()[0] if old_string.split() else ""
        similar_lines = [
            (line_number, line.strip()[:80])
            for line_number, line in enumerate(lines, 1)
            if first_term and first_term in line
        ][:5]

        message = f"old_string not found in {path}. Match whitespace and line breaks exactly."
        if similar_lines:
            message += "\nPossible similar lines:" + "".join(
                f"\n  Line {number}: {preview}" for number, preview in similar_lines
            )
        return ToolResult.error_result(message)

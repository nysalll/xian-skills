"""Safe, read-only local MCP server and Claude Desktop configuration helpers."""

from xian_skills.mcp.config_helper import (
    apply_claude_desktop_config,
    build_mcp_server_entry,
    default_claude_desktop_config_path,
)
from xian_skills.mcp.server import McpStdioServer, run_stdio_server

__all__ = [
    "McpStdioServer",
    "apply_claude_desktop_config",
    "build_mcp_server_entry",
    "default_claude_desktop_config_path",
    "run_stdio_server",
]

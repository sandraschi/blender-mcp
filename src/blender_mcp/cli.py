"""Command-line interface for Blender MCP."""

import argparse
import asyncio
import inspect
import logging
import sys
from pathlib import Path

from blender_mcp import __version__
from blender_mcp.client_configs import (
    CLIENTS,
    DEFAULT_HOST,
    DEFAULT_PORT,
    build_config,
    default_path,
    resolve_client,
    write_config,
)

logger = logging.getLogger(__name__)

#: One-line reload hint printed after writing a config, per canonical client.
RELOAD_HINTS = {
    "claude": "Restart Claude Desktop to load the new MCP server.",
    "vscode": (
        "VS Code picks up .vscode/mcp.json automatically; run 'MCP: List Servers' to verify "
        "(the user-level mcp.json lives in the VS Code profile directory, so the workspace file is used)."
    ),
    "codex": "Restart the Codex session to load the new MCP server.",
    "pi": "Run /reload (or /mcp) inside a Pendant/pi session to load the new MCP server.",
}


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Blender MCP - AI-Powered 3D Creation Server",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Blender MCP Server provides AI-powered 3D content creation through natural language.
Supports object construction, repository management, animation, rendering, and more.

EXAMPLES:
  # Run MCP server in stdio mode (default, used by most MCP clients)
  blender-mcp --stdio

  # Run the streamable HTTP server (endpoint: http://127.0.0.1:10849/mcp)
  blender-mcp --http --host 127.0.0.1 --port 10849

  # Install Claude Desktop configuration (user-level config file)
  blender-mcp --install-config --client claude

  # Install VS Code / GitHub Copilot configuration (.vscode/mcp.json in the workspace)
  blender-mcp --install-config --client vscode
  blender-mcp --install-config --client copilot

  # Install Codex CLI configuration (~/.codex/config.toml)
  blender-mcp --install-config --client codex

  # Install Pendant (pi) configuration (~/.pi/agent/mcp.json)
  blender-mcp --install-config --client pi

  # Print a rendered config without writing anything
  blender-mcp --install-config --client codex --print

  # Write a config for every supported client to its default location
  blender-mcp --install-config --client all

  # Render an HTTP transport entry instead of stdio
  blender-mcp --install-config --client vscode --transport http --port 10849

  # Check Blender installation and compatibility
  blender-mcp --check-blender

  # Run with debug logging
  blender-mcp --stdio --debug

ENVIRONMENT VARIABLES:
  BLENDER_EXECUTABLE    Path to Blender executable (auto-detected if not set)

For more information, visit: https://github.com/sandraschi/blender-mcp
        """,
    )

    parser.add_argument("--stdio", action="store_true", help="Run in stdio mode for MCP clients (default)")

    parser.add_argument("--http", action="store_true", help="Run in HTTP mode (streamable HTTP at /mcp)")

    parser.add_argument("--host", default=DEFAULT_HOST, help=f"Host to bind HTTP server to (default: {DEFAULT_HOST})")

    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"Port to bind HTTP server to (default: {DEFAULT_PORT})",
    )

    parser.add_argument("--debug", action="store_true", help="Enable debug logging")

    parser.add_argument(
        "--install-config",
        action="store_true",
        help="Write a ready-to-use MCP client config (choose the client with --client)",
    )

    parser.add_argument(
        "--client",
        choices=[*CLIENTS, "copilot", "all"],
        default=None,
        help="Client config to install: claude, vscode (alias: copilot), codex, pi, or all (default: claude)",
    )

    parser.add_argument(
        "--print",
        action="store_true",
        dest="print_config",
        help="Print the rendered config to stdout and write nothing",
    )

    parser.add_argument(
        "--write",
        metavar="PATH",
        type=Path,
        default=None,
        help="Write the config to this explicit path instead of the client's default location",
    )

    parser.add_argument(
        "--project",
        action="store_true",
        help="Use project/workspace-scoped default config paths instead of user-level ones",
    )

    parser.add_argument(
        "--transport",
        choices=["stdio", "http"],
        default=None,
        help="Transport for the rendered client config (default: stdio)",
    )

    parser.add_argument("--check-blender", action="store_true", help="Check Blender installation and compatibility")

    parser.add_argument(
        "--list-tools",
        action="store_true",
        help="List all available MCP tools and their descriptions",
    )

    parser.add_argument(
        "--show-config",
        action="store_true",
        help="Show current configuration and environment settings",
    )

    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    args = parser.parse_args()

    # Configure logging
    log_level = logging.DEBUG if args.debug else logging.INFO
    logging.basicConfig(level=log_level, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")

    logger = logging.getLogger(__name__)

    try:
        # Any config-related flag implies the config-install path; never silently ignore one.
        config_requested = any(
            (
                args.install_config,
                args.print_config,
                args.write is not None,
                args.client is not None,
                args.project,
                args.transport is not None,
            )
        )
        if config_requested:
            if args.print_config and args.write is not None:
                parser.error("--print and --write are mutually exclusive")
            install_client_config(
                client=args.client or "claude",
                transport=args.transport or "stdio",
                host=args.host,
                port=args.port,
                project=args.project,
                print_only=args.print_config,
                write_path=args.write,
            )
            return

        if args.check_blender:
            check_blender_installation()
            return

        if args.list_tools:
            list_available_tools()
            return

        if args.show_config:
            show_configuration()
            return

        if args.http:
            # Run HTTP server (streamable HTTP at /mcp plus /health)
            logger.info(f"Starting HTTP server on {args.host}:{args.port}")
            import uvicorn

            from blender_mcp.server import asgi_app

            uvicorn.run(asgi_app, host=args.host, port=args.port, log_level="debug" if args.debug else "info")
        else:
            # Run stdio mode (default for MCP clients)
            logger.info("Starting MCP server in stdio mode")
            from blender_mcp.server import main_stdio

            main_stdio()

    except KeyboardInterrupt:
        logger.info("Server stopped by user")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Server error: {e}")
        if args.debug:
            import traceback

            traceback.print_exc()
        sys.exit(1)


def install_client_config(
    *,
    client: str = "claude",
    transport: str = "stdio",
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    project: bool = False,
    print_only: bool = False,
    write_path: Path | None = None,
) -> None:
    """Render and install MCP client configuration(s).

    Args:
        client: One of claude, vscode, copilot, codex, pi, or all.
        transport: stdio or http.
        host: Host used in rendered HTTP URLs.
        port: Port used in rendered HTTP URLs.
        project: Use project/workspace-scoped default paths.
        print_only: Print the rendered config to stdout and write nothing.
        write_path: Explicit output path (single client only).
    """
    if client == "all":
        if write_path is not None:
            raise ValueError("--write requires a single --client, not 'all'")
        clients = list(CLIENTS)
    else:
        clients = [resolve_client(client)]

    for resolved in clients:
        text = build_config(resolved, transport=transport, host=host, port=port)
        if print_only:
            if len(clients) > 1:
                print(f"# --- {resolved} ---")
            print(text, end="")
            continue
        path = Path(write_path) if write_path is not None else default_path(resolved, project=project)
        write_config(resolved, path, text)
        print(f"{resolved}: wrote {path}")
        print(f"  {RELOAD_HINTS[resolved]}")


def install_claude_config():
    """Install Claude Desktop configuration (back-compat wrapper)."""
    install_client_config(client="claude")


def check_blender_installation():
    """Check Blender installation and compatibility."""
    import shutil
    import subprocess

    print("🔍 Checking Blender installation...")

    # Check if blender command is available
    blender_path = shutil.which("blender")
    if blender_path:
        print(f"✅ Blender found at: {blender_path}")

        # Try to get version
        try:
            result = subprocess.run([blender_path, "--version"], capture_output=True, text=True, timeout=10)

            if result.returncode == 0:
                # Extract version from first line
                version_line = result.stdout.strip().split("\n")[0]
                print(f"📦 {version_line}")

                # Check if version is compatible
                if "Blender 3." in version_line or "Blender 4." in version_line:
                    print("✅ Compatible version detected")
                else:
                    print("⚠️  Version might not be fully compatible (recommended: 3.0+)")
            else:
                print("⚠️  Could not determine Blender version")

        except subprocess.TimeoutExpired:
            print("⚠️  Blender command timed out")
        except Exception as e:
            print(f"⚠️  Error checking version: {e}")
    else:
        print("❌ Blender not found in PATH")
        print()
        print("To install Blender:")
        print("1. Download from: https://www.blender.org/download/")
        print("2. Add Blender to your system PATH")
        print("3. Or set BLENDER_PATH environment variable")

    # Check Python integration (import tests availability)
    try:
        import bpy  # noqa: F401

        print("Blender Python API (bpy) available")
    except ImportError:
        print("Blender Python API not available (normal for external MCP usage)")

    print()
    print("🎯 Blender MCP is ready to use with external Blender installations!")


def list_available_tools():
    """List all available MCP tools and their descriptions."""
    print("Available Blender MCP Tools")
    print("=" * 50)

    try:
        # Try to get the app and list tools directly
        from blender_mcp.app import get_app

        app = get_app()
        if app and hasattr(app, "list_tools"):
            tools = app.list_tools()
            if inspect.isawaitable(tools):
                tools = asyncio.run(tools)
            print(f"\nFound {len(tools)} registered tools:")
            for tool in tools:
                print(f"\n- {tool.name}")
                if hasattr(tool, "description") and tool.description:
                    print(f"  {tool.description}")
        else:
            print("MCP server not initialized. Run the server first to see available tools.")
    except Exception as e:
        print(f"Error retrieving tool information: {e}")
        print("Try running 'blender-mcp --stdio' first to initialize the server.")


def show_configuration():
    """Show current configuration and environment settings."""
    import os

    from blender_mcp.config import BLENDER_EXECUTABLE, DEFAULT_BLENDER_EXECUTABLE

    print("Blender MCP Configuration")
    print("=" * 40)

    print("Blender Executable:")
    print(f"   Configured: {BLENDER_EXECUTABLE}")
    print(f"   Default:    {DEFAULT_BLENDER_EXECUTABLE}")
    print(f"   From env:   {'BLENDER_EXECUTABLE' if os.environ.get('BLENDER_EXECUTABLE') else 'auto-detected'}")

    print("\nEnvironment Variables:")
    relevant_env_vars = ["BLENDER_EXECUTABLE", "BLENDER_PATH", "PYTHONPATH"]
    for var in relevant_env_vars:
        value = os.environ.get(var, "Not set")
        print(f"   {var}: {value}")

    print("\nSystem Information:")
    import platform

    print(f"   Platform: {platform.platform()}")
    print(f"   Python:   {platform.python_version()}")

    print("\nMCP Server Status:")
    try:
        from blender_mcp.app import get_app

        app = get_app()
        if app:
            print("   Server: Ready")
            print(f"   Tools registered: {len(app.list_tools()) if hasattr(app, 'list_tools') else 'Unknown'}")
        else:
            print("   Server: Not initialized")
    except Exception as e:
        print(f"   Server: Error - {e}")


if __name__ == "__main__":
    main()

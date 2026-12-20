"""Configuration settings for the Blender MCP server."""

import logging
import os
import shutil
from pathlib import Path

from blender_mcp.compat import *

logger = logging.getLogger(__name__)

# Minimum supported Blender (major, minor). 4.2 is the oldest LTS the generated
# scripts still shim for; 4.4 and 5.3 are the versions actually exercised.
MIN_BLENDER_VERSION = (4, 2)

_UNIX_BLENDER_CANDIDATES = [
    "/usr/bin/blender",
    "/usr/local/bin/blender",
    "/snap/bin/blender",
    "/Applications/Blender.app/Contents/MacOS/Blender",
]


def _version_key(folder: Path) -> tuple[int, ...]:
    """Sort key from a 'Blender 5.3' style folder name; unparseable names sort last."""
    parts = folder.name.replace("Blender", "").strip().split(".")
    try:
        return tuple(int(p) for p in parts)
    except ValueError:
        return (0,)


def find_blender_candidates() -> list[str]:
    """Return installed Blender executables, newest version first.

    Scans every ``Blender Foundation\\Blender X.Y`` folder under Program Files
    (any version, so new releases are picked up without a code change), then
    the PATH, then the usual Linux/macOS locations. Folders without a
    ``blender.exe`` (leftover data folders) are skipped.
    """
    found: list[str] = []
    for root_env in ("ProgramFiles", "ProgramW6432", "LOCALAPPDATA"):
        root = os.environ.get(root_env)
        if not root:
            continue
        foundation = Path(root) / "Blender Foundation"
        if not foundation.is_dir():
            continue
        for folder in sorted(foundation.glob("Blender*"), key=_version_key, reverse=True):
            exe = folder / "blender.exe"
            if exe.is_file() and str(exe) not in found:
                found.append(str(exe))
    on_path = shutil.which("blender")
    if on_path and on_path not in found:
        found.append(on_path)
    found.extend(p for p in _UNIX_BLENDER_CANDIDATES if Path(p).is_file() and p not in found)
    return found


def _find_default_blender() -> str:
    """Return the newest installed Blender, or an empty string when none is found."""
    candidates = find_blender_candidates()
    return candidates[0] if candidates else ""


DEFAULT_BLENDER_EXECUTABLE = _find_default_blender()

# Get Blender executable from environment variable or use default
BLENDER_EXECUTABLE: str = os.environ.get("BLENDER_EXECUTABLE", DEFAULT_BLENDER_EXECUTABLE)


# Validate Blender executable
def validate_blender_executable() -> bool:
    """Check if the Blender executable exists and is accessible.

    Returns:
        bool: True if the Blender executable is valid, False otherwise
    """
    if not BLENDER_EXECUTABLE:
        return False

    blender_path = Path(BLENDER_EXECUTABLE)
    return blender_path.exists() and blender_path.is_file()


# Configuration validation
def validate_config(config: dict) -> None:
    """Validate configuration parameters.

    Args:
        config: Configuration dictionary to validate

    Raises:
        ValueError: If configuration is invalid
    """
    required_keys = ["blender_executable", "operation_timeout", "max_parallel_operations"]
    for key in required_keys:
        if key not in config:
            raise ValueError(f"Missing required configuration key: {key}")

    # Validate operation_timeout
    if config.get("operation_timeout", 0) <= 0:
        raise ValueError("operation_timeout must be positive")

    # Validate max_parallel_operations
    if config.get("max_parallel_operations", 0) <= 0:
        raise ValueError("max_parallel_operations must be positive")

    # Validate blender_executable if provided
    if "blender_executable" in config:
        blender_path = Path(config["blender_executable"])
        if not blender_path.exists():
            raise ValueError(f"Blender executable not found at: {config['blender_executable']}")


# Log the Blender executable being used
if not validate_blender_executable():
    logger.warning(f"Blender executable not found at: {BLENDER_EXECUTABLE}")
    logger.warning("Please set the BLENDER_EXECUTABLE environment variable to the correct path.")
else:
    logger.info(f"Using Blender executable: {BLENDER_EXECUTABLE}")

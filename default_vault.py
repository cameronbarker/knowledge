"""Local CLI default for the general vault; never use this for untrusted tool inputs."""
import sys
from pathlib import Path

DEFAULT_VAULT = Path(__file__).resolve().parent / "local-vault" / "general"


def args_with_vault(commands=()):
    """Preserve an explicit first path; otherwise insert the local default."""
    args = sys.argv[1:]
    if not args or args[0].startswith("-") or args[0] in commands:
        return [str(DEFAULT_VAULT), *args]
    first = Path(args[0])
    if first.is_dir() or first.is_absolute() or "/" in args[0] or args[0].startswith("."):
        return args
    return [str(DEFAULT_VAULT), *args]

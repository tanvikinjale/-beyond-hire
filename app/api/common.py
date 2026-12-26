"""Small helpers that several API files use."""
import re
from pathlib import Path


def safe_name(name):
    """A file name without anything that could point to another folder."""
    return re.sub(r"[^\w.\-]", "_", Path(name or "file").name)[:120]

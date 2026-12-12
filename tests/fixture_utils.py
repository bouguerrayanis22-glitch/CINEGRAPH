import json
from pathlib import Path
from typing import Any


FIXTURE_DIRECTORY = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict[str, Any]:
    path = FIXTURE_DIRECTORY / name
    content = path.read_text(encoding="utf-8")
    if content.startswith("//"):
        content = content.split("\n", 1)[1]
    return json.loads(content)

import json
from pathlib import Path
from typing import Any


class JsonCache:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, key: str, value: dict[str, Any]) -> Path:
        target = self.root / f"{key}.json"
        target.write_text(json.dumps(value, ensure_ascii=False, default=str), encoding="utf-8")
        return target

    def get(self, key: str) -> dict[str, Any] | None:
        target = self.root / f"{key}.json"
        return json.loads(target.read_text(encoding="utf-8")) if target.exists() else None

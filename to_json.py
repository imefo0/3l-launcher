import tomllib
import json
from pathlib import Path
import os

def to_json(versions_path: Path):
    with open(versions_path, "rb") as f:
        versions = tomllib.load(f)

    temp_path = versions_path.with_suffix(".tmp")

    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(versions, f, indent=4, ensure_ascii=False)

    os.replace(temp_path, versions_path)
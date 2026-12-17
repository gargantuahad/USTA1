"""Write the API's OpenAPI schema to frontend/openapi.json (the frontend's typed client is generated
from it). CI runs this and fails if the committed file is out of date.

    venv/bin/python -m scripts.export_openapi
"""

import json
from pathlib import Path

from main import app

TARGET = Path(__file__).resolve().parents[2] / "frontend" / "openapi.json"


def main() -> None:
    TARGET.write_text(json.dumps(app.openapi(), indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    print(f"wrote {TARGET}")


if __name__ == "__main__":
    main()

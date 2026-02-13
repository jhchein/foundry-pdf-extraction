"""Demo script — Path A: direct extraction via Responses API.

Run::

    python examples/run_extract.py [path/to/document.pdf]

Defaults to the first PDF found in ``examples/files/`` if no argument is given.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from pathlib import Path

# allow ``python examples/run_extract.py`` from the repo root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

from src.extract import create_client, extract  # noqa: E402
from src.schemas import CustomsDocumentSchema  # noqa: E402

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)


def _find_default_pdf() -> Path:
    """Return the first PDF in ``examples/files/``."""
    files_dir = Path(__file__).resolve().parent / "files"
    pdfs = sorted(files_dir.glob("*.pdf"))
    if not pdfs:
        print("No PDFs found in examples/files/. Pass a path as argument.")
        sys.exit(1)
    return pdfs[0]


async def main() -> None:
    pdf_path = Path(sys.argv[1]) if len(sys.argv) > 1 else _find_default_pdf()
    print(f"Extracting from: {pdf_path}\n")

    with create_client() as client:
        result = await extract(pdf_path, CustomsDocumentSchema, client=client)

    print(json.dumps(result.model_dump(), indent=2, ensure_ascii=False))

    if result.status == "error":
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())

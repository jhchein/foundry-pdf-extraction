"""Path A — Direct model call via the OpenAI Responses API.

Sends a PDF (base64) plus a caller-defined JSON schema to GPT-5.x and returns
structured extraction results.  Uses ``AzureCliCredential`` — no API keys.

Usage::

    from pathlib import Path
    from src.schemas import CustomsDocumentSchema
    from src.extract import create_client, extract

    with create_client() as client:
        result = await extract(Path("examples/files/AEK75103364.pdf"),
                               CustomsDocumentSchema, client=client)
    print(result.model_dump_json(indent=2))
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from azure.ai.projects import AIProjectClient
from azure.identity import AzureCliCredential
from pydantic import BaseModel
from tenacity import retry, stop_after_attempt, wait_exponential

from src.schemas import ExtractionResult, Usage

if TYPE_CHECKING:
    from collections.abc import Iterator

    from openai import AzureOpenAI

logger = logging.getLogger(__name__)

_PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"

#: Timeout in seconds for the ``az`` CLI subprocess.
_CLI_PROCESS_TIMEOUT: int = 30


def _load_system_prompt() -> str:
    """Read the system prompt template from ``prompts/system.md``."""
    path = _PROMPTS_DIR / "system.md"
    return path.read_text(encoding="utf-8")


def _encode_pdf(pdf_path: Path) -> str:
    """Return the base64-encoded content of *pdf_path*."""
    data = pdf_path.read_bytes()
    return base64.b64encode(data).decode("utf-8")


def _patch_strict(obj: dict | list) -> None:
    """Recursively add ``additionalProperties: false`` and strip ``title``.

    OpenAI strict-mode JSON schema requires every object to declare
    ``additionalProperties: false`` and list all properties in ``required``.
    Pydantic's ``model_json_schema()`` omits these and adds ``title`` /
    ``default`` keys that are also rejected.
    """
    if isinstance(obj, list):
        for item in obj:
            if isinstance(item, (dict, list)):
                _patch_strict(item)
        return
    if not isinstance(obj, dict):
        return
    if "properties" in obj:
        obj.setdefault("additionalProperties", False)
        obj["required"] = list(obj["properties"].keys())
    obj.pop("title", None)
    obj.pop("default", None)
    for value in obj.values():
        if isinstance(value, (dict, list)):
            _patch_strict(value)


def _build_json_schema(schema: type[BaseModel]) -> dict:
    """Build the ``text.format`` parameter for structured output.

    The Responses API expects::

        text={"format": {"type": "json_schema", "name": "...",
                          "schema": {…}, "strict": True}}
    """
    json_schema = schema.model_json_schema()
    _patch_strict(json_schema)
    return {
        "format": {
            "type": "json_schema",
            "name": schema.__name__,
            "schema": json_schema,
            "strict": True,
        }
    }


# ── Client factory ──────────────────────────────────────────────────────────


@contextmanager
def create_client(*, endpoint: str | None = None) -> Iterator[AzureOpenAI]:
    """Create a reusable OpenAI client backed by Azure CLI auth.

    Authenticates **once** and yields the ``AzureOpenAI`` client.  The caller
    should use this as a context manager so the underlying resources are closed
    cleanly::

        with create_client() as client:
            r1 = await extract(pdf1, Schema, client=client)
            r2 = await extract(pdf2, Schema, client=client)
    """
    import os

    if endpoint is None:
        endpoint = os.environ["AZURE_AI_PROJECT_ENDPOINT"]

    tenant_id = os.environ.get("AZURE_TENANT_ID")

    with (
        AzureCliCredential(
            tenant_id=tenant_id,
            process_timeout=_CLI_PROCESS_TIMEOUT,
        ) as credential,
        AIProjectClient(endpoint=endpoint, credential=credential) as project_client,
        project_client.get_openai_client(api_version="2025-04-01-preview") as client,
    ):
        # Pre-warm the token cache so transient az-CLI timeouts surface
        # here rather than on the first API call.  Retries with backoff
        # handle the case where another process holds the CLI lock.
        from azure.identity import get_bearer_token_provider

        @retry(
            stop=stop_after_attempt(3),
            wait=wait_exponential(min=2, max=15),
            reraise=True,
            before_sleep=lambda rs: logger.warning(
                "Auth attempt %d failed, retrying…", rs.attempt_number
            ),
        )
        def _warm_token() -> None:
            get_bearer_token_provider(
                credential, "https://cognitiveservices.azure.com/.default"
            )()

        _warm_token()
        logger.info("Authenticated — OpenAI client ready")

        yield client


# ── Public API ──────────────────────────────────────────────────────────────


async def extract(
    pdf_path: Path,
    schema: type[BaseModel],
    *,
    client: AzureOpenAI | None = None,
    model: str | None = None,
    endpoint: str | None = None,
) -> ExtractionResult:
    """Extract structured data from a PDF using the Responses API.

    Parameters
    ----------
    pdf_path:
        Local path to the PDF file.
    schema:
        A Pydantic model class whose JSON schema describes the fields to extract.
    client:
        A pre-created ``AzureOpenAI`` client (from :func:`create_client`).
        If *None*, a throwaway client is created for this single call (handy for
        one-shot usage but slower for batches).
    model:
        The deployment name. Falls back to ``MODEL_DEPLOYMENT_NAME`` and then
        ``gpt-5.1-chat`` when omitted.
    endpoint:
        The Foundry project endpoint.  Falls back to ``AZURE_AI_PROJECT_ENDPOINT`` env var.

    Returns
    -------
    ExtractionResult
        Envelope with ``status``, ``data``, ``model``, ``usage``, and ``error``.
    """
    system_prompt = _load_system_prompt()
    b64 = _encode_pdf(pdf_path)
    resolved_model = model or os.environ.get("MODEL_DEPLOYMENT_NAME") or "gpt-5.1-chat"

    logger.info("Calling model=%s for %s", resolved_model, pdf_path.name)

    # If no client was provided, create one for this single call.
    if client is None:
        with create_client(endpoint=endpoint) as _client:
            return await extract(
                pdf_path,
                schema,
                client=_client,
                model=model,
                endpoint=endpoint,
            )

    try:
        # The sync OpenAI client is thread-safe; run in a thread so
        # multiple extract() calls can overlap I/O via asyncio.gather().
        response = await asyncio.to_thread(
            partial(
                client.responses.create,
                model=resolved_model,
                instructions=system_prompt,
                input=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "input_file",
                                "filename": pdf_path.name,
                                "file_data": f"data:application/pdf;base64,{b64}",
                            },
                            {
                                "type": "input_text",
                                "text": (
                                    "Extract the fields defined in the JSON schema "
                                    "from this document."
                                ),
                            },
                        ],
                    },
                ],
                text=_build_json_schema(schema),
            )
        )

        raw_text = response.output_text
        data = json.loads(raw_text)

        usage = Usage(
            prompt_tokens=getattr(response.usage, "input_tokens", 0),
            completion_tokens=getattr(response.usage, "output_tokens", 0),
            total_tokens=getattr(response.usage, "total_tokens", 0),
        )

        return ExtractionResult(
            status="success",
            data=data,
            model=resolved_model,
            usage=usage,
        )

    except Exception as exc:  # noqa: BLE001
        logger.exception("Extraction failed for %s", pdf_path.name)
        return ExtractionResult(
            status="error",
            model=resolved_model,
            error=str(exc),
        )

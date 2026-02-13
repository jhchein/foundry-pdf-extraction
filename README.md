# Document Extraction Demo

Extract structured data from PDFs using Azure AI Foundry (GPT-5.x) with structured output.

## Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) — Python package/project manager
- Azure CLI (`az login --tenant <tenant-id>`) — auth uses `AzureCliCredential`
- An Azure AI Foundry resource with a `gpt-5.1-chat` (or similar) deployment

## Setup

```bash
# Clone and enter the repo
cd document_extraction

# Install dependencies (creates .venv automatically)
uv sync

# Configure environment
cp .env.example .env
# Edit .env with your actual endpoint and deployment name

# Authenticate
az login
```

## Quick start

```bash
uv run examples/run_extract.py                          # uses first PDF in examples/files/
uv run examples/run_extract.py examples/files/AEK75103364.pdf  # specific file
```

## Custom extraction schemas

The `extract()` function accepts any Pydantic model as the extraction schema.
The built-in `CustomsDocumentSchema` (in `src/schemas.py`) covers generic
customs/trade document fields. To use your own:

```python
from pydantic import BaseModel, Field
from src.extract import extract

class MySchema(BaseModel):
    invoice_number: str | None = Field(None, description="Invoice number")
    total_amount: str | None = Field(None, description="Total with currency")

result = await extract(pdf_path, MySchema)
```

## Project structure

```
src/
├── __init__.py
├── extract.py         # Direct model call (Responses API + structured output)
└── schemas.py         # Pydantic models (ExtractionResult + example schema)
prompts/
└── system.md          # System prompt template
examples/
├── files/             # Customer PDFs (gitignored in public repos)
└── run_extract.py     # Demo: direct extraction
```

## Environment variables

| Variable                    | Description                                 | Example                                                                 |
| --------------------------- | ------------------------------------------- | ----------------------------------------------------------------------- |
| `AZURE_AI_PROJECT_ENDPOINT` | Foundry project endpoint                    | `https://your-resource.services.ai.azure.com/api/projects/your-project` |
| `MODEL_DEPLOYMENT_NAME`     | Model deployment name                       | `gpt-5.1-chat`                                                          |
| `AZURE_TENANT_ID`           | Entra ID tenant (pins `AzureCliCredential`) | `<your-tenant-id>`                                                      |

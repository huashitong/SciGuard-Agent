# SciGuard-Agent

SciGuard-Agent is a prototype for academic manuscript screening. It combines PDF parsing, figure OCR, formula-reference consistency checking, and annotated PDF export into a single workflow.

## What It Does

- Parse uploaded papers with MinerU.
- Extract figure text with PaddleOCR-VL.
- Send formula review tasks to a Dify workflow.
- Export annotated PDFs with highlights and comment bubbles.
- Provide both a Streamlit frontend and a FastAPI backend.

## Tech Stack

- `Streamlit` for the interactive frontend
- `FastAPI` for the backend API
- `PyMuPDF` for PDF reading and annotation
- `MinerU` for PDF structure extraction
- `PaddleOCR-VL` for figure OCR
- `Dify` for formula review workflow orchestration

## Project Structure

```text
SciGuard-Agent/
|- src/
|  |- app.py                  # Streamlit frontend
|  |- backend.py              # FastAPI backend
|  |- dify_client.py          # Dify workflow client
|  |- mineru_client.py        # MinerU client
|  \- paddleocr_vl_client.py  # PaddleOCR-VL client
|- data/
|  |- uploads/                # Uploaded source PDFs
|  \- outputs/                # Annotated output PDFs
|- tests/
\- requirements.txt
```

## Requirements

- Python `3.10+`
- Windows PowerShell or another shell that can set environment variables
- Access tokens for the external services you want to use

Install dependencies:

```powershell
conda create -n sciguard python=3.10 -y
conda activate sciguard
pip install -r requirements.txt
```

## Environment Variables

This project does not load `.env` files automatically. Set variables in your shell before starting the app.

### Required for real service calls

| Variable | Purpose |
| --- | --- |
| `DIFY_API_KEY` | Dify Workflow API key |
| `MINERU_TOKEN` | MinerU API token |
| `PADDLE_OCR_TOKEN` | PaddleOCR-VL API token |

### Optional

| Variable | Default | Purpose |
| --- | --- | --- |
| `DIFY_BASE_URL` | `https://api.dify.ai/v1` | Dify base URL |
| `MINERU_BASE_URL` | `https://mineru.net/api/v4` | MinerU base URL |
| `MINERU_MODEL` | `vlm` | MinerU model version |
| `PADDLE_OCR_JOB_URL` | `https://paddleocr.aistudio-app.com/api/v2/ocr/jobs` | PaddleOCR-VL job endpoint |
| `PADDLE_OCR_MODEL` | `PaddleOCR-VL-1.6` | PaddleOCR-VL model |
| `HTTP_PROXY` | empty | Optional proxy |
| `HTTPS_PROXY` | empty | Optional proxy |
| `NO_PROXY` | empty | Optional proxy bypass |

Example PowerShell setup:

```powershell
$env:DIFY_API_KEY="your_dify_api_key"
$env:DIFY_BASE_URL="https://api.dify.ai/v1"
$env:MINERU_TOKEN="your_mineru_token"
$env:PADDLE_OCR_TOKEN="your_paddleocr_token"
$env:NO_PROXY="127.0.0.1,localhost"
```

## Run The Project

Start the FastAPI backend:

```powershell
uvicorn src.backend:app --host 127.0.0.1 --port 8001 --reload
```

Start the Streamlit frontend in a second terminal:

```powershell
streamlit run src/app.py
```

Default local URLs:

- Backend: `http://127.0.0.1:8001`
- Frontend: `http://localhost:8501`

## Typical Workflow

1. Start the backend and frontend.
2. Upload a PDF in the Streamlit app.
3. Trigger PDF parsing.
4. Review formula-reference consistency.
5. Export the annotated PDF report.

## API Overview

### `GET /health`

Simple health check.

### `POST /parse/pdf`

Upload a PDF and parse it into structured page content.

Request:

- `multipart/form-data`
- field: `file`

### `POST /ocr/figure`

Run OCR for a figure file that already exists on disk.

Parameters:

- `file_path`
- `figure_id`

### `POST /review/formula`

Submit formula blocks and citation mentions for Dify-based review.

Example payload:

```json
{
  "task_id": "demo-task",
  "paper_title": "Sample Paper",
  "paper_text": "As shown in Equation (3)...",
  "formula_blocks": [
    {
      "id": "eq4",
      "formula_text": "k = A * exp(-E_a / (R * T))",
      "number": "(4)",
      "page_no": 3,
      "bbox": [80, 250, 480, 310]
    }
  ],
  "citation_mentions": [
    {
      "mention": "Equation (3)",
      "context": "As shown in Equation (3)...",
      "page_no": 3,
      "paragraph_id": "p_3_1"
    }
  ],
  "journal_language": "English"
}
```

### `POST /review/chart`

Run a basic chart-text consistency check.

### `POST /annotate/pdf`

Write review findings back into the source PDF and return a downloadable annotated file path.

## Stub Behavior

- If `MINERU_TOKEN` is missing, PDF parsing falls back to a built-in stub result.
- If `PADDLE_OCR_TOKEN` is missing, figure OCR falls back to a stub result.
- For production use, replace all placeholder or default credentials with your own.

## Current Status

This repository is a working prototype. The main flow is already connected, but the test coverage is still minimal and some review logic remains scaffold-level.

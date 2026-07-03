# SciGuard-Agent

## Quick Start

```bash
conda activate sciguard
代理地址
$env:HTTP_PROXY="http://127.0.0.1:7897"
$env:HTTPS_PROXY="http://127.0.0.1:7897"

conda activate sciguard
$env:NO_PROXY="127.0.0.1,localhost"
$env:DIFY_BASE_URL="https://api.dify.ai/v1"
$env:DIFY_API_KEY="你的 Workflow App API Key"

## Endpoints

- `POST /parse/pdf`
- `POST /ocr/figure`
- `POST /review/formula`
- `POST /review/chart`
- `POST /annotate/pdf`

## Notes

The current backend is a development scaffold with stubbed review logic.
It is ready for later integration with MinerU, PaddleOCR-VL, and Dify.

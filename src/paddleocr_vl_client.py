from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict

import requests
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


@dataclass
class PaddleOCRVLConfig:
    token: str
    model: str = "PaddleOCR-VL-1.6"
    job_url: str = "https://paddleocr.aistudio-app.com/api/v2/ocr/jobs"


class PaddleOCRVLClient:
    def __init__(self, config: PaddleOCRVLConfig | None = None) -> None:
        self.config = config or PaddleOCRVLConfig(
            token=os.getenv("PADDLE_OCR_TOKEN", "4a4518ddc519ca083b63dbc7c6b08b12b47fd772"),
            model=os.getenv("PADDLE_OCR_MODEL", "PaddleOCR-VL-1.6"),
            job_url=os.getenv("PADDLE_OCR_JOB_URL", "https://paddleocr.aistudio-app.com/api/v2/ocr/jobs"),
        )

    def _create_session(self) -> requests.Session:
        session = requests.Session()
        session.trust_env = False
        session.verify = False
        return session

    def recognize_figure(self, file_path: str) -> Dict[str, Any]:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Figure not found: {file_path}")

        if not self.config.token:
            return self._stub_result(path)

        headers = {
            "Authorization": f"bearer {self.config.token}",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }
        optional_payload = {
            "useDocOrientationClassify": False,
            "useDocUnwarping": False,
            "useChartRecognition": False,
        }
        data = {
            "model": self.config.model,
            "optionalPayload": json.dumps(optional_payload),
        }
        
        try:
            session = self._create_session()
            with path.open("rb") as f:
                files = {"file": f}
                response = session.post(self.config.job_url, headers=headers, data=data, files=files, timeout=120)
            response.raise_for_status()
            
            res_json = response.json()
            job_id = res_json["data"]["jobId"]
            
            # 开始轮询任务状态
            jsonl_url = None
            max_retries = 60  # 等待最多 5 分钟
            for _ in range(max_retries):
                job_result_response = session.get(f"{self.config.job_url}/{job_id}", headers=headers, timeout=30)
                job_result_response.raise_for_status()
                res_data = job_result_response.json()
                
                state = res_data["data"]["state"]
                if state == 'done':
                    jsonl_url = res_data['data']['resultUrl']['jsonUrl']
                    break
                elif state == 'failed':
                    error_msg = res_data['data'].get('errorMsg', 'Unknown error')
                    raise RuntimeError(f"PaddleOCR-VL job failed: {error_msg}")
                time.sleep(5)
                
            if not jsonl_url:
                raise TimeoutError("PaddleOCR-VL task timed out.")
                
            # 下载结果 jsonl 文件并解析
            jsonl_resp = session.get(jsonl_url, timeout=60)
            jsonl_resp.raise_for_status()
            
            lines = jsonl_resp.text.strip().split('\n')
            extracted_text = []
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                try:
                    page_data = json.loads(line)
                    result = page_data.get("result", {})
                    layout_results = result.get("layoutParsingResults", [])
                    for res in layout_results:
                        content = res.get("markdown", {}).get("text", "")
                        if content:
                            extracted_text.append({
                                "content": content,
                                "bbox": [0, 0, 100, 100],
                                "confidence": 0.95
                            })
                except Exception:
                    pass
            
            if not extracted_text:
                extracted_text = [{"content": jsonl_resp.text[:2000], "bbox": [0, 0, 100, 100], "confidence": 0.9}]
                
            return {
                "task_id": job_id,
                "figure_id": path.stem,
                "text": extracted_text,
                "source": "paddleocr_vl"
            }
            
        except Exception as exc:
            raise RuntimeError(f"PaddleOCR-VL failed: {exc}") from exc

    def _stub_result(self, path: Path) -> Dict[str, Any]:
        return {
            "task_id": path.stem,
            "figure_id": path.stem,
            "text": [
                {"content": "PaddleOCR-VL token not configured.", "bbox": [0, 0, 100, 20], "confidence": 0.99}
            ],
            "source": "paddleocr_stub",
        }

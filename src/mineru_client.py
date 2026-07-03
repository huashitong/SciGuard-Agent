from __future__ import annotations

import json
import os
import time
import zipfile
import io
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

import requests
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


@dataclass
class MinerUConfig:
    token: str
    model: str = "vlm"
    base_url: str = "https://mineru.net/api/v4"


class MinerUClient:
    def __init__(self, config: MinerUConfig | None = None) -> None:
        self.config = config or MinerUConfig(
            token=os.getenv("MINERU_TOKEN", ""),
            model=os.getenv("MINERU_MODEL", "vlm"),
            base_url=os.getenv("MINERU_BASE_URL", "https://mineru.net/api/v4"),
        )

    def _create_session(self) -> requests.Session:
        session = requests.Session()
        session.trust_env = False
        session.verify = False
        return session

    def parse_pdf(self, pdf_path: str) -> Dict[str, Any]:
        path = Path(pdf_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF not found: {pdf_path}")

        if not self.config.token:
            return self._stub_parse(path)

        # 1. 提交任务，获取预签名 PUT 链接和 batch_id
        filename = path.name
        data_id = str(uuid.uuid4())
        
        headers = {
            "Authorization": f"Bearer {self.config.token}",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }
        
        payload = {
            "files": [
                {
                    "name": filename,
                    "data_id": data_id
                }
            ],
            "model_version": self.config.model
        }
        
        try:
            session = self._create_session()
            url = f"{self.config.base_url.rstrip('/')}/file-urls/batch"
            response = session.post(url, headers=headers, json=payload, timeout=60)
            response.raise_for_status()
            res_data = response.json()
            
            if res_data.get("code") != 0:
                raise RuntimeError(f"MinerU API batch post failed: {res_data.get('msg')}")
                
            batch_id = res_data["data"]["batch_id"]
            upload_urls = res_data["data"]["file_urls"]
            if not upload_urls:
                raise RuntimeError("No upload URLs returned from MinerU API")
            upload_url = upload_urls[0]
            
            # 2. 用 PUT 方式把本地文件上传到 OSS 预签名链接
            with path.open("rb") as f:
                upload_headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                }
                upload_resp = session.put(upload_url, data=f, headers=upload_headers, timeout=120)
                upload_resp.raise_for_status()
                
            # 3. 循环轮询任务结果，直到完成
            result_url = f"{self.config.base_url.rstrip('/')}/extract-results/batch/{batch_id}"
            full_zip_url = None
            
            max_retries = 60  # 最多等待 5 分钟
            for _ in range(max_retries):
                res_status = session.get(result_url, headers=headers, timeout=30)
                res_status.raise_for_status()
                status_data = res_status.json()
                
                if status_data.get("code") == 0:
                    extract_results = status_data["data"]["extract_result"]
                    file_res = None
                    for item in extract_results:
                        if item.get("data_id") == data_id:
                            file_res = item
                            break
                            
                    if file_res:
                        state = file_res.get("state")
                        if state == "done":
                            full_zip_url = file_res.get("full_zip_url")
                            break
                        elif state == "failed":
                            raise RuntimeError(f"MinerU parse failed: {file_res.get('err_msg')}")
                            
                time.sleep(5)
                
            if not full_zip_url:
                raise TimeoutError("MinerU task timed out without completion.")
                
            # 4. 下载 zip 包并在内存中解压获取 model.json
            zip_resp = session.get(full_zip_url, timeout=120)
            zip_resp.raise_for_status()
            
            model_data = None
            with io.BytesIO(zip_resp.content) as zip_stream:
                with zipfile.ZipFile(zip_stream) as zip_file:
                    for zip_name in zip_file.namelist():
                        if zip_name.endswith('model.json'):
                            with zip_file.open(zip_name) as model_file:
                                content = model_file.read().decode('utf-8')
                                model_data = json.loads(content)
                                break
                                
            if model_data is None:
                raise RuntimeError("model.json not found in the downloaded ZIP file")
                
            # 5. 将 model.json 中的内容结构化转换为 page 列表
            pages = self._parse_model_json(model_data)
            
            return {
                "task_id": batch_id,
                "pdf_path": str(path),
                "pages": pages,
                "source": "mineru"
            }
            
        except Exception as exc:
            raise RuntimeError(f"MinerU parse failed: {exc}") from exc

    def _parse_model_json(self, model_data: Any) -> List[Dict[str, Any]]:
        pages_dict = {}
        
        def get_text_from_item(item):
            if not isinstance(item, dict):
                return ""
            return item.get("text") or item.get("content") or ""

        def traverse(node):
            if isinstance(node, list):
                for sub in node:
                    traverse(sub)
            elif isinstance(node, dict):
                if "page_idx" in node or "page_no" in node or "page" in node:
                    p_idx = node.get("page_idx")
                    if p_idx is None:
                        p_idx = node.get("page_no")
                    if p_idx is None:
                        p_idx = node.get("page")
                    
                    try:
                        p_num = int(p_idx) + 1
                    except (ValueError, TypeError):
                        p_num = 1
                    
                    if p_num not in pages_dict:
                        pages_dict[p_num] = {"page_no": p_num, "text_blocks": [], "blocks": []}
                    
                    pages_dict[p_num]["blocks"].append(node)
                    txt = get_text_from_item(node)
                    if txt:
                        pages_dict[p_num]["text_blocks"].append(txt)
                else:
                    for val in node.values():
                        if isinstance(val, (list, dict)):
                            traverse(val)
                            
        traverse(model_data)
        
        if not pages_dict:
            text_content = ""
            if isinstance(model_data, str):
                text_content = model_data
            elif isinstance(model_data, list):
                def gather_text(node):
                    nonlocal text_content
                    if isinstance(node, list):
                        for sub in node:
                            gather_text(sub)
                    elif isinstance(node, dict):
                        txt = get_text_from_item(node)
                        if txt:
                            text_content += txt + "\n"
                        for val in node.values():
                            if isinstance(val, (list, dict)):
                                gather_text(val)
                gather_text(model_data)
            return [{
                "page_no": 1,
                "text": text_content or "Parsed successfully, but no page structure found.",
                "blocks": []
            }]
            
        pages = []
        for p_num in sorted(pages_dict.keys()):
            p_data = pages_dict[p_num]
            pages.append({
                "page_no": p_num,
                "text": "\n".join(p_data["text_blocks"]),
                "blocks": p_data["blocks"]
            })
        return pages

    def _stub_parse(self, path: Path) -> Dict[str, Any]:
        return {
            "task_id": path.stem,
            "pdf_path": str(path),
            "pages": [
                {
                    "page_no": 1,
                    "text": "An Electrochemical Study on Battery Degradation Mechanisms\nAbstract:\nThis paper investigates battery degradation mechanisms under various temperature environments. The chemical reaction rate of the cathode layer significantly influences the total energy density.",
                    "blocks": [],
                },
                {
                    "page_no": 2,
                    "text": "Experimental Setup:\nThe batteries were cycled at different C-rates. We measured the temperature of the cells continuously to capture thermal behaviors.",
                    "blocks": [],
                },
                {
                    "page_no": 3,
                    "text": "The chemical reaction rate of the cathode layer significantly influences the total energy density. As illustrated in Equation (3), the relationship between temperature and degradation speed follows the classical Arrhenius law. However, in our practical experiments, a deviation was observed at lower temperatures.",
                    "blocks": [
                        {
                            "type": "equation",
                            "formula_text": "k = A * exp(-E_a / (R * T))",
                            "number": "(4)",
                            "page_no": 3,
                            "bbox": [80, 250, 480, 310],
                            "id": "eq4"
                        }
                    ],
                }
            ],
            "source": "mineru_stub",
        }

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any, Dict, Optional

import requests


@dataclass
class DifyConfig:
    api_key: str
    base_url: str = "https://api.dify.ai/v1"


class DifyClient:
    def __init__(self, config: Optional[DifyConfig] = None) -> None:
        self.config = config or DifyConfig(
            api_key=os.getenv("DIFY_API_KEY", "app-n5RL515L0XjeHMTp6EnrI2xp"),
            base_url=os.getenv("DIFY_BASE_URL", "https://api.dify.ai/v1").rstrip("/"),
        )

    def run_workflow(
        self,
        inputs: Dict[str, Any],
        user: str = "sciguard-backend",
    ) -> Dict[str, Any]:
        """调用 Dify Workflow API（/workflows/run），返回原始响应 JSON。"""
        if not self.config.api_key:
            raise RuntimeError("DIFY_API_KEY is not configured")

        url = f"{self.config.base_url}/workflows/run"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "inputs": inputs,
            "response_mode": "blocking",
            "user": user,
        }

        response = requests.post(url, headers=headers, json=payload, timeout=120)
        if response.status_code >= 400:
            raise RuntimeError(
                f"Dify workflow request failed: status={response.status_code}, body={response.text}"
            )
        return response.json()

    def review_formula(
        self,
        task_id: str,
        paper_title: str,
        paper_text: str,
        formula_blocks: Any,
        citation_mentions: Any,
        journal_language: str,
    ) -> Dict[str, Any]:
        inputs = {
            "task_id": task_id,
            "paper_title": paper_title,
            "paper_text": paper_text,
            "formula_blocks": self._to_json_text(formula_blocks),
            "citation_mentions": self._to_json_text(citation_mentions),
            "journal_language": journal_language,
        }
        workflow_result = self.run_workflow(inputs=inputs)
        return self._extract_formula_result(workflow_result)

    def _extract_formula_result(self, dify_result: Dict[str, Any]) -> Dict[str, Any]:
        # Workflow API 响应结构: {"workflow_run_id": ..., "data": {"outputs": {...}, "status": "succeeded", ...}}
        data = dify_result.get("data", {})
        outputs = data.get("outputs", {}) if isinstance(data, dict) else {}

        # 兜底：部分旧版 Dify 或 Chatflow 响应会带 answer 字段
        answer_text = dify_result.get("answer", "")
        answer_json = self._extract_json_from_text(answer_text) if answer_text else {}

        candidates = [
            outputs.get("formula_review_result"),
            outputs.get("llmreview_result"),   # Dify Workflow 实际输出字段名
            outputs.get("result"),
            outputs,
            answer_json.get("formula_review_result") if isinstance(answer_json, dict) else None,
            answer_json,
            dify_result.get("formula_review_result"),
            dify_result,
        ]
        for candidate in candidates:
            result = self._normalize_candidate(candidate)
            if result:
                return result

        return {
            "status": "warning",
            "error_type": "dify_result_parse_error",
            "description": f"Dify 返回结果中未找到 formula_review_result: {dify_result}",
            "confidence": 0.0,
        }

    def _normalize_candidate(self, candidate: Any) -> Dict[str, Any]:
        if isinstance(candidate, str):
            candidate = self._extract_json_from_text(candidate)
        if not isinstance(candidate, dict):
            return {}
        if "formula_review_result" in candidate and isinstance(candidate["formula_review_result"], dict):
            candidate = candidate["formula_review_result"]
        if "check_item" in candidate or "status" in candidate or "error_type" in candidate:
            return candidate
        return {}

    def _extract_json_from_text(self, text: str) -> Dict[str, Any]:
        text = text.strip()
        try:
            parsed = json.loads(text)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            pass

        match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL | re.IGNORECASE)
        if match:
            try:
                parsed = json.loads(match.group(1))
                return parsed if isinstance(parsed, dict) else {}
            except json.JSONDecodeError:
                pass

        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                parsed = json.loads(match.group(0))
                return parsed if isinstance(parsed, dict) else {}
            except json.JSONDecodeError:
                pass

        return {}

    def _to_json_text(self, value: Any) -> str:
        if value is None:
            return "[]"
        if isinstance(value, str):
            return value
        return json.dumps(value, ensure_ascii=False)

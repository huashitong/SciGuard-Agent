"""快速验证 Dify Workflow API 连通性"""
import json
import requests

url = "https://api.dify.ai/v1/workflows/run"
headers = {
    "Authorization": "Bearer app-n5RL515L0XjeHMTp6EnrI2xp",
    "Content-Type": "application/json",
}
payload = {
    "inputs": {
        "task_id": "test-001",
        "paper_title": "Test Paper",
        "paper_text": "As shown in Equation (1), E = mc^2.",
        "formula_blocks": '[{"id":"eq1","formula_text":"E = mc^2","number":"(1)","page_no":1}]',
        "citation_mentions": '[{"mention":"Equation (1)","context":"As shown in Equation (1)","page_no":1,"paragraph_id":"p1"}]',
        "journal_language": "English",
    },
    "response_mode": "blocking",
    "user": "sciguard-backend",
}

resp = requests.post(url, headers=headers, json=payload, timeout=120)
print("Status:", resp.status_code)
print("Response:")
print(json.dumps(resp.json(), ensure_ascii=False, indent=2)[:3000])

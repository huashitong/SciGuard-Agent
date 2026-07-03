import requests
import json

def test_formula_review():
    url = "http://127.0.0.1:8001/review/formula"
    
    # 模拟前端发送的请求体
    payload = {
        "task_id": "test-task-001",
        "formula_id": "eq-1",
        "formula_text": "E = mc^2",
        "reference_text": "正如公式(1)所示",
        "context_text": "在这一章节中，我们将讨论质量与能量的转换关系。正如公式(2)所示，能量E等于质量m乘以光速c的平方。"
    }
    
    print(f"发送请求到: {url}")
    print(f"请求数据:\n{json.dumps(payload, indent=2, ensure_ascii=False)}")
    print("-" * 40)
    
    try:
        response = requests.post(url, json=payload)
        response.raise_for_status()
        result = response.json()
        print("收到后端的响应:")
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except requests.exceptions.RequestException as e:
        print(f"请求失败: {e}")
        if hasattr(e, 'response') and e.response is not None:
            print(f"详细错误: {e.response.text}")

if __name__ == "__main__":
    test_formula_review()

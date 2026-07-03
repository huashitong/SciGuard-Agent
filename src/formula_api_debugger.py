import streamlit as st
import requests
import uuid

st.set_page_config(page_title="SciGuard-Agent", layout="wide")
st.title("SciGuard-Agent")
st.caption("Multi-modal academic journal pre-review compliance assistant")

st.markdown("---")
st.subheader("公式审查测试 (Formula Review)")

with st.form("formula_review_form"):
    st.write("请在此输入要审查的公式及对应上下文")
    
    col1, col2 = st.columns(2)
    with col1:
        formula_text = st.text_area("公式内容 (Formula Content)", value="E = mc^2", height=100)
    with col2:
        reference_text = st.text_area("引用文本 (Reference Text)", value="正如公式(1)所示", height=100)
        
    context_text = st.text_area("上下文文本 (Context Text)", value="在这一章节中，我们将讨论质量与能量的转换关系。正如公式(2)所示，能量E等于质量m乘以光速c的平方。", height=100)
    
    submitted = st.form_submit_button("开始审查 (Run Review)")

if submitted:
    with st.spinner("正在请求 Dify 大模型进行审查，请稍候..."):
        payload = {
            "task_id": str(uuid.uuid4()),
            "formula_id": "test-eq",
            "formula_text": formula_text,
            "reference_text": reference_text,
            "context_text": context_text
        }
        
        try:
            response = requests.post("http://127.0.0.1:8000/review/formula", json=payload)
            response.raise_for_status()
            result = response.json()
            
            st.success("审查完成！")
            
            status = result.get("status", "unknown")
            color = "green" if status == "pass" else "orange" if status in ["warning", "notice"] else "red"
            
            st.markdown(f"**审查状态**: :{color}[**{status.upper()}**]")
            st.markdown(f"**错误类型**: {result.get('error_type')}")
            st.markdown(f"**详细描述**: {result.get('description')}")
            
            with st.expander("查看完整返回 JSON"):
                st.json(result)
                
        except Exception as e:
            st.error(f"请求失败: {str(e)}")

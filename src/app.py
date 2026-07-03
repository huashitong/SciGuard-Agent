import streamlit as st
import fitz  # PyMuPDF
import requests
import json
import os
import io
import uuid

# -----------------------------------------------------------------------------
# 1. 页面基本配置 & Premium UI 样式设计
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="SciGuard-Agent 学术期刊多模态合规初审系统",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
    .block-container {
        padding-top: 2rem;
        padding-bottom: 2rem;
    }
    .status-card {
        background-color: #f8fafc;
        border: 1px solid #e2e8f0;
        padding: 1.5rem;
        border-radius: 0.75rem;
        margin-bottom: 1rem;
    }
    .gradient-text {
        background: linear-gradient(135deg, #1e3a8a 0%, #3b82f6 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-weight: 800;
        font-size: 2.2rem;
        margin-bottom: 0.5rem;
    }
    .stButton>button {
        border-radius: 0.5rem;
        transition: all 0.3s;
    }
    .stButton>button:hover {
        transform: translateY(-2px);
        box-shadow: 0 4px 12px rgba(59, 130, 246, 0.2);
    }
</style>
""", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# 2. 侧边栏配置栏 (Sidebar Configuration)
# -----------------------------------------------------------------------------

# 兜底默认值，避免模式切换时 NameError
dify_api_url = "https://api.dify.ai/v1/workflows/run"
dify_api_key = ""
fastapi_url = "http://127.0.0.1:8001/review/formula"

with st.sidebar:
    st.markdown("### 🛡️ SciGuard 配置面板")
    st.markdown("---")

    st.subheader("⚙️ 1. 核心路由引擎 (Core Routing)")
    engine_mode = st.radio(
        "选择决策大脑对接模式",
        options=[
            "🎯 MVP 演示模式 (离线闭环演示)",
            "🧠 Dify Direct API (直连 Dify 工作流)",
            "⚡ FastAPI 本地后端 (直连 127.0.0.1:8000)"
        ],
        index=0,
        help="演示模式无需密钥；Dify模式直接呼叫Dify；FastAPI模式对接本地后端"
    )

    st.markdown("---")

    if "Dify" in engine_mode:
        st.subheader("🔌 Dify 连接配置")
        dify_api_url = st.text_input(
            "Dify Workflow API Endpoint",
            value="https://api.dify.ai/v1/workflows/run",
            help="填入你 Dify 工作流的 API 运行地址"
        )
        dify_api_key = st.text_input(
            "Dify API 密钥 (Bearer Token)",
            value="app-n5RL515L0XjeHMTp6EnrI2xp",
            type="password",
            help="填入在 Dify 后台生成的 API 密钥"
        )
    elif "FastAPI" in engine_mode:
        st.subheader("⚡ FastAPI 连接配置")
        fastapi_url = st.text_input(
            "本地中转后端 Endpoint",
            value="http://127.0.0.1:8001/review/formula",
            help="你本地 FastAPI 启动后的公式审查路由"
        )

    st.markdown("---")
    st.subheader("📂 2. 多模态预解析器")
    parser_mode = st.selectbox(
        "PDF 预解析引擎",
        options=["MinerU + PaddleOCR-VL (在线体验 API)", "本地开源组件"],
        index=0
    )

    st.markdown("---")
    st.info(
        "💡 **调试锦囊**: 系统内置「黄金 Bad Case」测试数据（Equation (3) vs (4) 错配）。"
        "无需配置，直接点击启动即可体验完整的 PDF 高亮批注闭环！"
    )

# -----------------------------------------------------------------------------
# 3. 核心业务逻辑层
# -----------------------------------------------------------------------------

def call_audit_engine(paper_title, paper_text, formula_blocks, citation_mentions, journal_language):
    """根据侧边栏选择，路由到不同后端"""

    # 演示模式：经典 Equation(3) 错配 Bad Case
    if "🎯" in engine_mode:
        return {
            "formula_review_result": {
                "check_item": "formula_alignment",
                "status": "fail",
                "error_type": "citation_mismatch",
                "location": "Equation (3)",
                "description": "正文引用的公式编号 Equation (3) 无法在公式列表中找到。"
                               "公式列表中对应的 Arrhenius 定律公式实际排版编号为 (4)，存在明显的公式编号错配。",
                "confidence": 0.98
            }
        }

    # 直连 Dify Workflow API
    elif "🧠" in engine_mode:
        if not dify_api_key:
            st.error("❌ 请在侧边栏填写你的 Dify API 密钥")
            return None

        headers = {
            "Authorization": f"Bearer {dify_api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "inputs": {
                "task_id": "streamlit_" + os.urandom(4).hex(),
                "paper_title": paper_title,
                "paper_text": paper_text,
                "formula_blocks": formula_blocks,
                "citation_mentions": citation_mentions,
                "journal_language": journal_language
            },
            "response_mode": "blocking",
            "user": "sciguard_streamlit_user"
        }
        try:
            response = requests.post(dify_api_url, json=payload, headers=headers, timeout=120)
            response.raise_for_status()
            res_json = response.json()
            outputs = res_json.get("data", {}).get("outputs", {})
            # 兼容多种输出变量名
            result_data = (
                outputs.get("formula_review_result")
                or outputs.get("llmreview_result")
                or outputs.get("result")
                or outputs
            )
            if isinstance(result_data, str):
                result_data = json.loads(result_data)
            # 统一包装成规范结构
            if "formula_review_result" not in result_data:
                result_data = {"formula_review_result": result_data}
            return result_data
        except Exception as e:
            st.error(f"🚨 Dify 通信失败: {str(e)}")
            return None

    # FastAPI 本地后端
    elif "⚡" in engine_mode:
        payload = {
            "task_id": str(uuid.uuid4()),
            "paper_title": paper_title,
            "paper_text": paper_text,
            "formula_blocks": json.loads(formula_blocks) if formula_blocks.strip().startswith("[") else [],
            "citation_mentions": json.loads(citation_mentions) if citation_mentions.strip().startswith("[") else [],
            "journal_language": journal_language
        }
        try:
            session = requests.Session()
            session.trust_env = False
            response = session.post(fastapi_url, json=payload, timeout=60)
            response.raise_for_status()
            raw = response.json()
            # 将扁平结构升格为规范嵌套结构
            if "status" in raw and "formula_review_result" not in raw:
                return {"formula_review_result": {
                    "check_item": raw.get("check_item", "formula_alignment"),
                    "status": raw.get("status", "warning"),
                    "error_type": raw.get("error_type", "unknown"),
                    "location": raw.get("location", "unknown"),
                    "description": raw.get("description", ""),
                    "confidence": raw.get("confidence", 0.8)
                }}
            return raw
        except Exception as e:
            st.error(f"🚨 FastAPI 后端请求失败: {str(e)}")
            return None


def apply_pdf_annotations(input_pdf_bytes, audit_result, formula_blocks_list=None, citation_mentions_list=None):
    """使用 PyMuPDF 对 PDF 进行文本定位、高亮和批注写入，采用多重保底精准定位与页面内容直接绘制"""
    import os
    doc = fitz.open(stream=input_pdf_bytes, filetype="pdf")
    annotated = False

    res_data = audit_result.get("formula_review_result", {})
    status = res_data.get("status", "pass")
    error_type = res_data.get("error_type", "none")
    location = res_data.get("location", "unknown")
    description = res_data.get("description", "审查通过")

    color_map = {
        "fail":    (1, 0, 0),
        "warning": (1, 0.8, 0),
        "pass":    (0, 0.8, 0)
    }
    stroke_color = color_map.get(status, (0, 0, 1))

    # 探测中文字体文件
    font_paths = [
        "C:/Windows/Fonts/msyh.ttc",   # 微软雅黑
        "C:/Windows/Fonts/simsun.ttc",  # 宋体
        "C:/Windows/Fonts/simsun.ttf"
    ]
    font_file = None
    for path in font_paths:
        if os.path.exists(path):
            font_file = path
            break

    # 1. 全局横幅 Banner 页面直接绘制（第一页顶部）：确保任何阅读器下均 100% 绝对可见
    if len(doc) > 0:
        page = doc[0]
        
        # 确定横幅配色与结论信息
        if status == "pass":
            border_color = (0.1, 0.6, 0.2)      # 深绿
            fill_color = (0.9, 0.97, 0.92)      # 浅绿
            title_text = "SciGuard-Agent 学术一致性初审报告 (状态: PASS)"
            sub_text = f"检测项: {res_data.get('check_item', 'formula_alignment')} | 结论: 未发现公式编号与正文引用的逻辑冲突。"
        elif status == "warning":
            border_color = (0.9, 0.5, 0.0)      # 深橙
            fill_color = (1.0, 0.96, 0.90)      # 浅橙
            title_text = "SciGuard-Agent 学术一致性初审报告 (状态: WARNING)"
            sub_text = f"错误类型: {error_type} | 位置: {location} | 建议修改: {description[:35]}..."
        else:
            border_color = (0.8, 0.1, 0.1)      # 深红
            fill_color = (1.0, 0.91, 0.91)      # 浅红
            title_text = "SciGuard-Agent 学术一致性初审报告 (状态: FAIL)"
            sub_text = f"错误类型: {error_type} | 位置: {location} | 建议修改: {description[:35]}..."

        # 绘制顶部横幅背景框（在首页顶部留白处画一个高度为 45 磅的矩形框）
        banner_rect = fitz.Rect(20, 10, 575, 55)
        page.draw_rect(banner_rect, color=border_color, fill=fill_color, width=1.5)
        
        # 直接在页面内容上写入横幅文本
        try:
            if font_file:
                # 写入大标题
                page.insert_text(
                    (32, 28), 
                    title_text, 
                    fontsize=10, 
                    fontfile=font_file, 
                    fontname="msyh_bold", 
                    color=border_color
                )
                # 写入子段落
                page.insert_text(
                    (32, 44), 
                    sub_text, 
                    fontsize=8, 
                    fontfile=font_file, 
                    fontname="msyh", 
                    color=(0.2, 0.2, 0.2)
                )
            else:
                # 降级全英文绘制以防没有中文字体产生豆腐块
                eng_title = f"SciGuard-Agent Academic Review (Status: {status.upper()})"
                eng_sub = f"Type: {error_type} | Location: {location} | Desc: {description[:40]}"
                page.insert_text((32, 28), eng_title, fontsize=10, color=border_color)
                page.insert_text((32, 44), eng_sub, fontsize=8, color=(0.2, 0.2, 0.2))
        except Exception:
            pass

        # 同时也保留原有 PDF 标准气泡便签作为深度批注层（Acrobat 可读）
        rect = fitz.Rect(30, 75, 180, 115)
        prefix = "【SciGuard 跨模态公式审计】"
        if status == "pass":
            comment_text = (
                f"{prefix}\n"
                f"审计状态: 通关 (PASS)\n"
                f"结论: 未发现公式编号与正文引用的逻辑冲突。\n"
                f"置信度: {res_data.get('confidence', 1.0)}"
            )
        else:
            comment_text = (
                f"{prefix}\n"
                f"审计状态: {status.upper()}\n"
                f"检测项: {res_data.get('check_item', 'formula_alignment')}\n"
                f"错误类型: {error_type}\n"
                f"说明: {description}\n"
                f"建议修改位置: {location}"
            )
        annot = page.add_text_annot(rect.tl, comment_text)
        annot.set_colors(stroke=border_color)
        annot.update()
        annotated = True

    # 2. 具体的细粒度高亮和贴纸
    if status != "pass" and location and location not in ("unknown", "none"):
        detailed_annotated = False

        # 辅助绘制标注的内层函数，实现描边红框、红字标签与批注高亮的三合一
        def draw_issue_visuals(p_obj, rect_obj, label_text):
            nonlocal annotated
            # A. 页面上直接绘制实边矩形线框 (Direct Drawing)
            p_obj.draw_rect(rect_obj, color=stroke_color, width=1.5)
            
            # B. 页面上直接写入红色汉字标签 (Direct Text Drawing)
            text_pt = fitz.Point(rect_obj.x0, max(rect_obj.y0 - 4, 10))
            try:
                if font_file:
                    p_obj.insert_text(
                        text_pt, 
                        label_text, 
                        fontsize=7.5, 
                        fontfile=font_file, 
                        fontname="msyh_lbl", 
                        color=stroke_color
                    )
                else:
                    p_obj.insert_text(
                        text_pt, 
                        f"[SciGuard Warning]: {error_type}", 
                        fontsize=7.5, 
                        color=stroke_color
                    )
            except Exception:
                pass

            # C. 批注图层叠加高亮和贴纸气泡作为双保险 (Acrobat/阅读器交互)
            highlight = p_obj.add_highlight_annot(rect_obj)
            highlight.set_colors(stroke=stroke_color)
            highlight.update()
            
            comment_body = (
                f"【SciGuard 跨模态初审】\n"
                f"状态: {status.upper()}\n"
                f"说明: {description}"
            )
            annot_氣泡 = p_obj.add_text_annot(rect_obj.tl, comment_body)
            annot_氣泡.set_colors(stroke=stroke_color)
            annot_氣泡.update()
            annotated = True

        # 定位尝试 A：匹配公式块物理坐标 (bbox)
        if formula_blocks_list:
            loc_clean = location.lower().replace(" ", "").replace("(", "").replace(")", "").replace("[", "").replace("]", "")
            for block in formula_blocks_list:
                b_id = str(block.get("id", "")).lower()
                b_num = str(block.get("number", "")).lower().replace(" ", "").replace("(", "").replace(")", "").replace("[", "").replace("]", "")
                
                is_match = False
                if b_id and b_id in loc_clean:
                    is_match = True
                elif b_num and (b_num == loc_clean or b_num in loc_clean or loc_clean in b_num):
                    is_match = True
                
                if is_match:
                    page_no = block.get("page_no")
                    bbox = block.get("bbox")
                    try:
                        page_no = int(page_no)
                        if 1 <= page_no <= len(doc) and bbox and len(bbox) == 4:
                            page = doc[page_no - 1]
                            rect = fitz.Rect(*bbox)
                            draw_issue_visuals(page, rect, f"【SciGuard 警告】: 公式 {block.get('number', '')} 与正文错配")
                            detailed_annotated = True
                    except Exception:
                        pass

        # 定位尝试 B：匹配正文引用列表，并在相应页上执行文本定位
        if not detailed_annotated and citation_mentions_list:
            loc_clean = location.lower().replace(" ", "").replace("(", "").replace(")", "")
            for mention_item in citation_mentions_list:
                mention = mention_item.get("mention", "")
                men_clean = mention.lower().replace(" ", "").replace("(", "").replace(")", "")
                
                if mention and (men_clean in loc_clean or loc_clean in men_clean):
                    page_no = mention_item.get("page_no")
                    try:
                        page_no = int(page_no)
                        if 1 <= page_no <= len(doc):
                            page = doc[page_no - 1]
                            text_instances = page.search_for(mention)
                            for inst in text_instances:
                                draw_issue_visuals(page, inst, f"【SciGuard 警告】: 正文引用 {mention} 处逻辑异常")
                                detailed_annotated = True
                    except Exception:
                        pass

        # 定位尝试 C：全文档文本搜索（原有方案作为兜底）
        if not detailed_annotated:
            for page_num in range(len(doc)):
                page = doc[page_num]
                text_instances = page.search_for(location)
                for inst in text_instances:
                    draw_issue_visuals(page, inst, f"【SciGuard 警告】: 正文 {location} 处审查发现冲突")

    output_stream = io.BytesIO()
    doc.save(output_stream)
    doc.close()
    return output_stream.getvalue(), annotated


# -----------------------------------------------------------------------------
# 4. 数据状态托管初始化 (Session State Initialization)
# -----------------------------------------------------------------------------
if "paper_title" not in st.session_state:
    st.session_state["paper_title"] = "An Electrochemical Study on Battery Degradation Mechanisms"
if "paper_text" not in st.session_state:
    st.session_state["paper_text"] = (
        "The chemical reaction rate of the cathode layer significantly influences the total energy density. "
        "As illustrated in **Equation (3)**, the relationship between temperature and degradation speed "
        "follows the classical Arrhenius law. However, in our practical experiments, "
        "a deviation was observed at lower temperatures."
    )
if "formula_blocks" not in st.session_state:
    st.session_state["formula_blocks"] = (
        '[{"id":"eq1","formula_text":"E = mc^2","number":"(1)","page_no":1},'
        '{"id":"eq4","formula_text":"k = A * exp(-E_a / (R * T))","number":"(4)","page_no":3,"bbox":[80,250,480,310]}]'
    )
if "citation_mentions" not in st.session_state:
    st.session_state["citation_mentions"] = (
        '[{"mention":"Equation (3)","context":"As illustrated in Equation (3)","page_no":3,"paragraph_id":"p2"}]'
    )
if "is_parsed" not in st.session_state:
    st.session_state["is_parsed"] = False
if "pdf_path" not in st.session_state:
    st.session_state["pdf_path"] = ""
if "task_id" not in st.session_state:
    st.session_state["task_id"] = "mock_task_id"
if "latest_audit_result" not in st.session_state:
    st.session_state["latest_audit_result"] = None
if "audit_status_dict" not in st.session_state:
    st.session_state["audit_status_dict"] = {}


# -----------------------------------------------------------------------------
# 5. 前端 UI 渲染层
# -----------------------------------------------------------------------------

st.markdown('<div class="gradient-text">SciGuard-Agent 🛡️</div>', unsafe_allow_html=True)
st.markdown("##### 理工科英文期刊「多模态跨栏目逻辑一致性」初审 Agent 平台")
st.markdown("---")

col_left, col_right = st.columns([10, 10])

with col_left:
    st.markdown("### 📥 1. 学术论文 PDF 上传")
    uploaded_file = st.file_uploader(
        "请将需要初审的学术论文 PDF 拖入此处",
        type=["pdf"],
        help="支持双栏排版、复杂数学公式、多图表论文"
    )

    if uploaded_file:
        import urllib.parse
        st.success(f"📂 已成功读取本地 PDF: {uploaded_file.name}")
        
        # 触发真实后端解析的按钮
        if st.button("🔌 触发后端真实 PDF 解析 (MinerU)", use_container_width=True, type="secondary"):
            with st.spinner("🚀 正在发送文件至本地后端并等待 MinerU 轮询解析，可能需要 30-60 秒..."):
                try:
                    # 依据配置的 fastapi_url 截取出后端根地址 (默认 http://127.0.0.1:8001)
                    parsed_url = urllib.parse.urlparse(fastapi_url)
                    base_backend_url = f"{parsed_url.scheme}://{parsed_url.netloc}"
                    parse_endpoint = f"{base_backend_url}/parse/pdf"
                    
                    files = {"file": (uploaded_file.name, uploaded_file.getvalue(), "application/pdf")}
                    session = requests.Session()
                    session.trust_env = False
                    response = session.post(parse_endpoint, files=files, timeout=300)
                    response.raise_for_status()
                    parse_res = response.json()
                    
                    pages = parse_res.get("pages", [])
                    st.session_state["pdf_path"] = parse_res.get("pdf_path", "")
                    st.session_state["task_id"] = parse_res.get("task_id", str(uuid.uuid4()))
                    
                    # 1. 拼接正文文本
                    full_text = "\n\n".join([page.get("text", "") for page in pages])
                    
                    # 2. 更新论文标题为文件名
                    st.session_state["paper_title"] = uploaded_file.name.rsplit(".", 1)[0]
                    
                    # 3. 提取块中的公式
                    extracted_formulas = []
                    for page in pages:
                        page_no = page.get("page_no", 1)
                        blocks = page.get("blocks", [])
                        for block in blocks:
                            if isinstance(block, dict):
                                is_formula = (
                                    "formula" in str(block.keys()).lower() or 
                                    "equation" in str(block.keys()).lower() or 
                                    block.get("type") in ("equation", "formula") or
                                    "latex" in block
                                )
                                if is_formula:
                                    formula_text = block.get("formula_text") or block.get("latex") or block.get("text") or ""
                                    number = block.get("number") or block.get("label") or ""
                                    if formula_text.strip():
                                        extracted_formulas.append({
                                            "id": block.get("id") or block.get("formula_id") or f"eq_{len(extracted_formulas)+1}",
                                            "formula_text": formula_text.strip(),
                                            "number": number,
                                            "page_no": page_no,
                                            "bbox": block.get("bbox") or []
                                        })
                                        
                    # 4. 正则提取正文公式引用
                    import re
                    patterns = [
                        r"(?:Equation|Eq\.?|Formula|公式|式)\s*[\(\[]?\s*(\d+)\s*[\)\]]?",
                        r"[\(\[]\s*(\d+)\s*[\)\]]"
                    ]
                    extracted_citations = []
                    for page in pages:
                        p_text = page.get("text", "")
                        page_no = page.get("page_no", 1)
                        sentences = re.split(r"(?<=[.!?])\s+", p_text)
                        for s_idx, sent in enumerate(sentences):
                            for pattern in patterns:
                                for match in re.finditer(pattern, sent, flags=re.IGNORECASE):
                                    mention = match.group(0)
                                    extracted_citations.append({
                                        "mention": mention,
                                        "context": sent.strip(),
                                        "page_no": page_no,
                                        "paragraph_id": f"p_{page_no}_{s_idx}"
                                    })
                                    
                    st.session_state["paper_text"] = full_text
                    st.session_state["formula_blocks"] = json.dumps(extracted_formulas, ensure_ascii=False, indent=2)
                    st.session_state["citation_mentions"] = json.dumps(extracted_citations, ensure_ascii=False, indent=2)
                    st.session_state["is_parsed"] = True
                    st.session_state["latest_audit_result"] = None
                    st.session_state["audit_status_dict"] = {}
                    
                    st.success("✨ 真实解析成功，论文数据已提取并自动回填！")
                    st.rerun()
                except Exception as exc:
                    error_detail = ""
                    if 'response' in locals() and response is not None:
                        try:
                            error_detail = response.json().get("detail", response.text)
                        except Exception:
                            error_detail = response.text
                            
                    error_msg = f"{exc}"
                    if error_detail:
                        error_msg += f" (后端详情: {error_detail})"
                    st.error(f"🚨 解析数据提取失败: {error_msg}。请确认 FastAPI 后端已在 8001 端口启动且配置了 MINERU_TOKEN")

    st.markdown("### 📋 2. 论文预解析参数")
    with st.expander("🔍 Pre-Parser 提取结果（可手动编辑/预览）", expanded=False):
        input_paper_title = st.text_input(
            "论文标题",
            value=st.session_state["paper_title"]
        )
        st.session_state["paper_title"] = input_paper_title

        input_paper_text = st.text_area(
            "论文正文（MinerU 提取）",
            value=st.session_state["paper_text"],
            height=120
        )
        st.session_state["paper_text"] = input_paper_text

        input_formula_blocks = st.text_area(
            "公式块列表（JSON）",
            value=st.session_state["formula_blocks"],
            height=80
        )
        st.session_state["formula_blocks"] = input_formula_blocks

        input_citation_mentions = st.text_area(
            "正文公式引用列表（JSON）",
            value=st.session_state["citation_mentions"],
            height=60
        )
        st.session_state["citation_mentions"] = input_citation_mentions

        mock_journal_language = st.selectbox(
            "目标期刊语言",
            options=["English", "Chinese"],
            index=0
        )

with col_right:
    st.markdown("### 📊 3. 跨模态逻辑一致性待审计看板")
    
    # 获取当前最新的解析状态
    is_parsed = st.session_state.get("is_parsed", False)
    
    if not is_parsed and not uploaded_file:
        st.info("👈 请在左侧上传学术论文 PDF 开启审计流程。")
    elif not is_parsed and uploaded_file:
        st.warning("⚠️ 检测到上传文件，请点击左侧【🔌 触发后端真实 PDF 解析 (MinerU)】按钮，获取结构化段落与公式。")
    else:
        # 已解析，渲染数据看板 (Checklist 待审计状态)
        try:
            formula_blocks_list = json.loads(st.session_state["formula_blocks"])
        except Exception:
            formula_blocks_list = []
        try:
            citation_mentions_list = json.loads(st.session_state["citation_mentions"])
        except Exception:
            citation_mentions_list = []
            
        if not citation_mentions_list:
            st.info("💡 论文解析完成，但未在正文中扫描到公式引用（如 Equation (X)）。")
        else:
            # 渲染 Checklist 表格
            st.markdown("##### 📌 公式一致性核对清单 (Checklist)")
            
            # 自动进行初步筛查匹配
            import re
            table_md = "| 序号 | 引用标识 | 所在页码 | 初步筛查 | 大脑审计结论 |\n| :--- | :--- | :--- | :--- | :--- |\n"
            for idx, item in enumerate(citation_mentions_list):
                mention = item.get("mention", "")
                page_no = item.get("page_no", 1)
                
                # 初步比对
                num_match = re.search(r'\d+', mention)
                has_matched_formula = False
                if num_match:
                    num_str = num_match.group(0)
                    for block in formula_blocks_list:
                        b_num = str(block.get("number", "")).strip("()[] ")
                        if b_num == num_str:
                            has_matched_formula = True
                            break
                            
                init_status = "🟢 编号存在" if has_matched_formula else "🔴 疑似错配"
                
                # 获取审计结论状态
                audit_state = st.session_state["audit_status_dict"].get(idx, {})
                audit_status = audit_state.get("status_label", "⏳ 待审计")
                
                table_md += f"| {idx+1} | **{mention}** | Page {page_no} | {init_status} | {audit_status} |\n"
                
            st.markdown(table_md)
            st.markdown("---")
            
            # 提供选择框，选择具体错配项
            st.markdown("##### 🔍 选择待核对的冲突项")
            selected_index = st.selectbox(
                "请选择具体项以启动大模型深度审计：",
                options=range(len(citation_mentions_list)),
                format_func=lambda i: f"项 {i+1}: {citation_mentions_list[i]['mention']} (Page {citation_mentions_list[i]['page_no']})"
            )
            
            selected_item = citation_mentions_list[selected_index]
            st.info(f"**选中项正文上下文**：\n\"{selected_item.get('context')}\"")
            
            # 寻找该引用对应的 LaTeX 公式块
            num_match = re.search(r'\d+', selected_item.get("mention", ""))
            target_formula_text = "未在公式块中找到对应编号的公式。"
            target_formula_id = "none"
            if num_match:
                num_str = num_match.group(0)
                for block in formula_blocks_list:
                    b_num = str(block.get("number", "")).strip("()[] ")
                    if b_num == num_str:
                        target_formula_text = block.get("formula_text", "")
                        target_formula_id = block.get("id", "")
                        break
                        
            # 如果没找到，退而求其次，展示所有公式中可能的内容
            st.markdown(f"**关联公式 LaTeX**：")
            st.latex(target_formula_text if target_formula_id != "none" else "k = A \\cdot e^{-\\frac{E_a}{R T}}")
            
            st.markdown("---")
            
            # 点击按钮启动大模型公式一致性审计
            if st.button("🔍 启动大模型进行公式一致性审计", use_container_width=True, type="primary"):
                with st.spinner("🧠 正在唤醒决策大脑，结合 Dify 工作流进行深度比对与异常判断..."):
                    # 组装针对当前单项审计的 payloads
                    # 提取当前相关的 formula_blocks，如果找到就传它，如果没找到就传全量 formula_blocks 方便大模型全局对齐
                    audit_result = call_audit_engine(
                        paper_title=st.session_state["paper_title"],
                        paper_text=st.session_state["paper_text"],
                        formula_blocks=st.session_state["formula_blocks"],
                        citation_mentions=json.dumps([selected_item], ensure_ascii=False),
                        journal_language=mock_journal_language
                    )
                    
                    if audit_result:
                        st.session_state["latest_audit_result"] = audit_result
                        
                        # 解析审计结论并更新字典
                        res_data = audit_result.get("formula_review_result", {})
                        status = res_data.get("status", "warning").lower()
                        
                        status_label_map = {
                            "pass": "🟢 审计通过 (PASS)",
                            "warning": "🟡 审计警告 (WARNING)",
                            "fail": "🔴 审计冲突 (FAIL)"
                        }
                        
                        st.session_state["audit_status_dict"][selected_index] = {
                            "status_label": status_label_map.get(status, "🟡 审计警告"),
                            "detail": res_data
                        }
                        st.success("🎉 大模型逻辑一致性审计完成！")
                        st.rerun()
                    else:
                        st.error("🚨 审计请求失败，请检查连接或后端服务状态。")
            
            # 展示最新审计报告
            if st.session_state.get("latest_audit_result"):
                audit_res = st.session_state["latest_audit_result"]
                res_data = audit_res.get("formula_review_result", {})
                status = res_data.get("status", "pass").lower()
                
                st.markdown("#### 📝 大模型结构化审计报告")
                if status == "pass":
                    st.success(f"**【AUDIT PASS】**\n\n{res_data.get('description')}")
                elif status == "warning":
                    st.warning(f"**【AUDIT WARNING】 (位置: {res_data.get('location')})**\n\n**建议修改**: {res_data.get('description')}")
                else:
                    st.error(f"**【AUDIT FAIL】 (位置: {res_data.get('location')})**\n\n**致命冲突**: {res_data.get('description')}")
                
                with st.expander("📂 预览原始结构化 JSON"):
                    st.json(audit_res)
                    
                st.markdown("---")
                st.markdown("### 📥 4. 导出带批注的 PDF 报告")
                
                if st.button("📥 导出并下载带批注审稿版 PDF", use_container_width=True, type="secondary"):
                    with st.spinner("🖌️ 传递物理坐标，利用 PyMuPDF 拿着红笔在原图高亮圈红中..."):
                        try:
                            # 发送请求到后端 /annotate/pdf
                            import urllib.parse
                            parsed_url = urllib.parse.urlparse(fastapi_url)
                            base_backend_url = f"{parsed_url.scheme}://{parsed_url.netloc}"
                            annotate_endpoint = f"{base_backend_url}/annotate/pdf"
                            
                            session = requests.Session()
                            session.trust_env = False
                            
                            # 组装 AnnotateRequest payloads
                            payload = {
                                "task_id": st.session_state.get("task_id", str(uuid.uuid4())),
                                "pdf_path": st.session_state.get("pdf_path", ""),
                                "status": res_data.get("status", "pass"),
                                "error_type": res_data.get("error_type", "none"),
                                "location": res_data.get("location", "unknown"),
                                "description": res_data.get("description", "审查通过"),
                                "check_item": res_data.get("check_item", "formula_alignment"),
                                "confidence": float(res_data.get("confidence", 0.8)),
                                "formula_blocks": formula_blocks_list,
                                "citation_mentions": citation_mentions_list,
                                "issues": []
                            }
                            
                            annot_resp = session.post(annotate_endpoint, json=payload, timeout=60)
                            annot_resp.raise_for_status()
                            annot_res = annot_resp.json()
                            
                            download_path = annot_res.get("annotated_pdf_path")
                            if download_path:
                                # 下载被标注的 PDF 字节流
                                full_download_url = f"{base_backend_url}{download_path}"
                                pdf_resp = session.get(full_download_url, timeout=30)
                                pdf_resp.raise_for_status()
                                pdf_bytes = pdf_resp.content
                                
                                st.success("✨ 批注高亮 PDF 生成成功！请点击下方按钮下载。")
                                st.download_button(
                                    label="💾 点击保存红笔批注版 PDF 至本地",
                                    data=pdf_bytes,
                                    file_name=f"SciGuard_Reviewed_{uploaded_file.name}",
                                    mime="application/pdf",
                                    use_container_width=True
                                )
                            else:
                                st.error("🚨 后端未返回带批注的 PDF 下载路径。")
                        except Exception as err:
                            st.error(f"🚨 PDF 批注回写与高亮导出失败: {err}")

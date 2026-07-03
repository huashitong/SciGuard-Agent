from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import fitz
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.mineru_client import MinerUClient
from src.paddleocr_vl_client import PaddleOCRVLClient
from src.dify_client import DifyClient

BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = BASE_DIR / "data" / "uploads"
OUTPUT_DIR = BASE_DIR / "data" / "outputs"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="SciGuard-Agent Backend", version="1.0.0")
app.mount("/outputs", StaticFiles(directory=str(OUTPUT_DIR)), name="outputs")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

mineru_client = MinerUClient()
paddle_client = PaddleOCRVLClient()
dify_client = DifyClient()


class FigureReviewRequest(BaseModel):
    task_id: str
    figure_id: str
    figure_text: Optional[str] = None
    caption: Optional[str] = None
    context_text: Optional[str] = None


class FormulaReviewRequest(BaseModel):
    task_id: str
    paper_title: str = "Untitled Paper"
    paper_text: str = ""
    formula_blocks: List[Dict[str, Any]] = Field(default_factory=list)
    citation_mentions: List[Dict[str, Any]] = Field(default_factory=list)
    journal_language: str = "English"

    # 兼容旧版测试脚本字段，后续前端可逐步切换到上面的工作流字段。
    formula_id: Optional[str] = None
    formula_text: Optional[str] = None
    reference_text: Optional[str] = None
    context_text: Optional[str] = None


class AnnotateRequest(BaseModel):
    task_id: str
    pdf_path: str
    status: str = "pass"
    error_type: str = "none"
    location: str = "unknown"
    description: str = "审查通过"
    check_item: str = "formula_alignment"
    confidence: float = 0.8
    formula_blocks: List[Dict[str, Any]] = Field(default_factory=list)
    citation_mentions: List[Dict[str, Any]] = Field(default_factory=list)
    issues: List[Dict[str, Any]] = Field(default_factory=list)


class ParseResult(BaseModel):
    task_id: str
    pdf_path: str
    pages: List[Dict[str, Any]]
    source: str = "mineru"


class OcrResult(BaseModel):
    task_id: str
    figure_id: str
    text: List[Dict[str, Any]]
    source: str = "paddleocr_vl"


class ReviewResult(BaseModel):
    task_id: str
    check_item: str
    status: str
    error_type: str
    description: str
    confidence: float = 0.8
    location: Optional[str] = "unknown"


class AnnotateResult(BaseModel):
    task_id: str
    annotated_pdf_path: str


@app.get("/")
def read_index() -> HTMLResponse:
    index_path = BASE_DIR / "index.html"
    if index_path.exists():
        return HTMLResponse(content=index_path.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h3>SciGuard Frontend index.html not found in root.</h3>")


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.post("/parse/pdf", response_model=ParseResult)
async def parse_pdf(file: UploadFile = File(...)) -> ParseResult:
    task_id = str(uuid.uuid4())
    pdf_path = UPLOAD_DIR / f"{task_id}_{file.filename}"
    content = await file.read()
    pdf_path.write_bytes(content)

    try:
        result = mineru_client.parse_pdf(str(pdf_path))
        pages = result.get("pages", [])
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"MinerU parse failed: {exc}") from exc

    return ParseResult(task_id=task_id, pdf_path=str(pdf_path), pages=pages, source="mineru")


@app.post("/ocr/figure", response_model=OcrResult)
def ocr_figure(file_path: str, figure_id: str) -> OcrResult:
    try:
        result = paddle_client.recognize_figure(file_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"PaddleOCR-VL failed: {exc}") from exc

    text = result.get("text") or result.get("pages") or [{"content": "", "bbox": [0, 0, 0, 0], "confidence": 0.0}]
    return OcrResult(task_id=str(uuid.uuid4()), figure_id=figure_id, text=text, source="paddleocr_vl")


@app.post("/review/formula", response_model=ReviewResult)
def review_formula(payload: FormulaReviewRequest) -> ReviewResult:
    formula_blocks = payload.formula_blocks
    citation_mentions = payload.citation_mentions
    paper_text = payload.paper_text or payload.context_text or ""

    if not formula_blocks and payload.formula_text:
        formula_blocks = [
            {
                "id": payload.formula_id or "unknown_formula",
                "formula_text": payload.formula_text,
                "number": "unknown",
                "page_no": "unknown",
            }
        ]

    if not citation_mentions and payload.reference_text:
        citation_mentions = [
            {
                "mention": payload.reference_text,
                "context": paper_text,
                "page_no": "unknown",
                "paragraph_id": "unknown",
            }
        ]

    try:
        result_dict = dify_client.review_formula(
            task_id=payload.task_id,
            paper_title=payload.paper_title,
            paper_text=paper_text,
            formula_blocks=formula_blocks,
            citation_mentions=citation_mentions,
            journal_language=payload.journal_language,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Dify API failed: {exc}") from exc

    status = result_dict.get("status", "warning").lower()
    if status not in ("pass", "notice", "warning", "fail"):
        status = "warning"

    return ReviewResult(
        task_id=payload.task_id,
        check_item=result_dict.get("check_item", "formula_alignment"),
        status=status,
        error_type=result_dict.get("error_type", "unknown_error"),
        description=result_dict.get("description", "No description provided."),
        confidence=float(result_dict.get("confidence", 0.8)),
        location=result_dict.get("location", "unknown"),
    )


@app.post("/review/chart", response_model=ReviewResult)
def review_chart(payload: FigureReviewRequest) -> ReviewResult:
    text = (payload.figure_text or "") + " " + (payload.context_text or "")
    if any("中" <= ch <= "鿿" for ch in text):
        return ReviewResult(
            task_id=payload.task_id,
            check_item="chart_text_consistency",
            status="fail",
            error_type="图表中文字符污染",
            description="检测到图表或上下文包含中文字符，请确认是否符合期刊要求。",
            confidence=0.93,
        )
    return ReviewResult(
        task_id=payload.task_id,
        check_item="chart_text_consistency",
        status="pass",
        error_type="none",
        description="未发现明显图文冲突。",
        confidence=0.86,
    )


@app.post("/annotate/pdf", response_model=AnnotateResult)
def annotate_pdf(payload: AnnotateRequest) -> AnnotateResult:
    input_path = Path(payload.pdf_path)
    if not input_path.exists():
        raise HTTPException(status_code=404, detail="pdf not found")

    doc = fitz.open(str(input_path))
    status = payload.status.lower()
    error_type = payload.error_type
    location = payload.location
    description = payload.description
    check_item = payload.check_item
    confidence = payload.confidence
    formula_blocks = payload.formula_blocks
    citation_mentions = payload.citation_mentions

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
        if Path(path).exists():
            font_file = path
            break

    # 1. 全局横幅 Banner 页面直接绘制（第一页顶部）
    if len(doc) > 0:
        page = doc[0]
        
        # 确定横幅内容
        if status == "pass":
            border_color = (0.1, 0.6, 0.2)
            fill_color = (0.9, 0.97, 0.92)
            title_text = "SciGuard-Agent 学术一致性初审报告 (状态: PASS)"
            sub_text = f"检测项: {check_item} | 结论: 未发现公式编号与正文引用的逻辑冲突。"
        elif status == "warning":
            border_color = (0.9, 0.5, 0.0)
            fill_color = (1.0, 0.96, 0.90)
            title_text = "SciGuard-Agent 学术一致性初审报告 (状态: WARNING)"
            sub_text = f"错误类型: {error_type} | 位置: {location} | 建议修改: {description[:35]}..."
        else:
            border_color = (0.8, 0.1, 0.1)
            fill_color = (1.0, 0.91, 0.91)
            title_text = "SciGuard-Agent 学术一致性初审报告 (状态: FAIL)"
            sub_text = f"错误类型: {error_type} | 位置: {location} | 建议修改: {description[:35]}..."

        # 绘制背景框
        banner_rect = fitz.Rect(20, 10, 575, 55)
        page.draw_rect(banner_rect, color=border_color, fill=fill_color, width=1.5)
        
        try:
            if font_file:
                page.insert_text((32, 28), title_text, fontsize=10, fontfile=font_file, fontname="msyh_bold", color=border_color)
                page.insert_text((32, 44), sub_text, fontsize=8, fontfile=font_file, fontname="msyh", color=(0.2, 0.2, 0.2))
            else:
                eng_title = f"SciGuard-Agent Academic Review (Status: {status.upper()})"
                eng_sub = f"Type: {error_type} | Location: {location} | Desc: {description[:40]}"
                page.insert_text((32, 28), eng_title, fontsize=10, color=border_color)
                page.insert_text((32, 44), eng_sub, fontsize=8, color=(0.2, 0.2, 0.2))
        except Exception:
            pass

        # 同时也保留气泡便签作为标准批注层
        rect = fitz.Rect(30, 75, 180, 115)
        prefix = "【SciGuard 跨模态公式审计】"
        if status == "pass":
            comment_text = f"{prefix}\n审计状态: 通关 (PASS)\n结论: 未发现公式编号与正文引用的逻辑冲突。\n置信度: {confidence}"
        else:
            comment_text = f"{prefix}\n审计状态: {status.upper()}\n检测项: {check_item}\n错误类型: {error_type}\n说明: {description}\n建议修改位置: {location}"
        
        annot = page.add_text_annot(rect.tl, comment_text)
        annot.set_colors(stroke=border_color)
        annot.update()

    # 2. 具体的细粒度高亮和贴纸
    if status != "pass" and location and location not in ("unknown", "none"):
        detailed_annotated = False

        def draw_issue_visuals(p_obj, rect_obj, label_text):
            p_obj.draw_rect(rect_obj, color=stroke_color, width=1.5)
            text_pt = fitz.Point(rect_obj.x0, max(rect_obj.y0 - 4, 10))
            try:
                if font_file:
                    p_obj.insert_text(text_pt, label_text, fontsize=7.5, fontfile=font_file, fontname="msyh_lbl", color=stroke_color)
                else:
                    p_obj.insert_text(text_pt, f"[SciGuard Warning]: {error_type}", fontsize=7.5, color=stroke_color)
            except Exception:
                pass

            highlight = p_obj.add_highlight_annot(rect_obj)
            highlight.set_colors(stroke=stroke_color)
            highlight.update()
            
            comment_body = f"【SciGuard 跨模态初审】\n状态: {status.upper()}\n说明: {description}"
            annot_bubble = p_obj.add_text_annot(rect_obj.tl, comment_body)
            annot_bubble.set_colors(stroke=stroke_color)
            annot_bubble.update()

        # A. 物理坐标匹配
        if formula_blocks:
            loc_clean = location.lower().replace(" ", "").replace("(", "").replace(")", "").replace("[", "").replace("]", "")
            for block in formula_blocks:
                b_id = str(block.get("id", "")).lower()
                b_num = str(block.get("number", "")).lower().replace(" ", "").replace("(", "").replace(")", "").replace("[", "").replace("]", "")
                is_match = (b_id and b_id in loc_clean) or (b_num and (b_num == loc_clean or b_num in loc_clean or loc_clean in b_num))
                if is_match:
                    page_no = block.get("page_no")
                    bbox = block.get("bbox")
                    try:
                        page_no = int(page_no)
                        if 1 <= page_no <= len(doc) and bbox and len(bbox) == 4:
                            draw_issue_visuals(doc[page_no - 1], fitz.Rect(*bbox), f"【SciGuard 警告】: 公式 {block.get('number', '')} 与正文错配")
                            detailed_annotated = True
                    except Exception:
                        pass

        # B. 引用匹配
        if not detailed_annotated and citation_mentions:
            loc_clean = location.lower().replace(" ", "").replace("(", "").replace(")", "")
            for mention_item in citation_mentions:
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

        # C. 文本匹配作为兜底
        if not detailed_annotated:
            for page_num in range(len(doc)):
                page = doc[page_num]
                text_instances = page.search_for(location)
                for inst in text_instances:
                    draw_issue_visuals(page, inst, f"【SciGuard 警告】: 正文 {location} 处审查发现冲突")

    # 兼容以前的手动传入 issues（如旧测试脚本）
    if payload.issues:
        for issue in payload.issues:
            page_no = int(issue.get("page_no", 1))
            bbox = issue.get("bbox", [72, 72, 300, 120])
            if 1 <= page_no <= len(doc):
                page = doc[page_no - 1]
                rect = fitz.Rect(*bbox)
                page.draw_rect(rect, color=(1, 0, 0), width=1.5)
                page.add_highlight_annot(rect)
                page.insert_text((rect.x0, max(rect.y0 - 5, 10)), issue.get("description", "SciGuard issue"), fontsize=8, color=(1, 0, 0))

    output_path = OUTPUT_DIR / f"{payload.task_id}_annotated.pdf"
    doc.save(str(output_path))
    doc.close()

    download_url = f"/outputs/{payload.task_id}_annotated.pdf"
    return AnnotateResult(task_id=payload.task_id, annotated_pdf_path=download_url)

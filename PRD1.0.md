###  1. 产品概述  
**产品名称 : **SciGuard-Agent（暂定：多模态学术期刊初审合规专家）  

**产品定位**：一款面向理工科期刊编辑部的多模态 AI 审稿辅助 Agent。通过自动化解析复杂排版、提取公式与图表数据，在 1 分钟内完成传统人工需要 30 分钟的“格式与多模态逻辑初审”，降低退修率。  

**核心技术栈**：MinerU（文档布局解析、公式提取） + PaddleOCR-VL（图表文字识别、视觉元素审计） + 大语言模型（逻辑推理、合规报告生成）。  

###  目标用户与核心痛点  
#### **角色 A：期刊责任编辑**
使用场景：每天面对成百上千篇的自由投稿（PDF 格式），需要在送给同行评审（Peer Review）之前进行学术规范初审。

痛点：

公式及符号灾难：无法快速核对论文正文提及的公式编号与实际公式是否对齐，手动核对极易漏看。

图文不符（致命痛点）：审稿人经常发现正文结论（如“效率提升了 20%”）与图片中的实验图表（折线图上显示的实际数字）对不准，人工比对极其耗时。

图表学术规范：图表内文字未翻译（全中文）、单位不符合期刊规范（如错用国际单位）。

#### **角色 B：投稿科研人员（Secondary User）**
使用场景：在正式投递期刊前，进行自我合规性检查。

痛点：由于不熟悉特定期刊的复杂图表和公式规范，频繁因“格式不符”被秒拒，拉长发表周期。

### 需求列表
#### 【公式与正文关联审查模块】需求规格
1. 功能概述：
2. 自动解析论文中的数学公式，核对正文中的公式引用编号（如“见公式 3”）与公式实际排版编号是否一致，并检查符号是否存在解析缺失或格式破损。
3. 业务逻辑流程（Data Flow）：
    1. 解析层（MinerU）：输入论文 PDF，利用 MinerU 的 Magic-PDF 能力，将全文转化为结构化 Markdown。正文中的公式自动转化为 LaTeX 标准代码（如 `$$E=mc^2$$`），并保留公式右侧的编号（如 `(1)`）。
    2. 提取层（Agent 预处理）：Agent 通过正则或语义提取正文中所有的引用声明（如 "Equation 1", "Eq. 1", "公式 (1)"）。
    3. 推理层（LLM决策）：大模型比对“正文引用编号”与“公式实际编号”的上下映射关系。
4. 输入与输出（I/O）：
    1. 输入：论文 PDF。
    2. 输出（JSON/前端展示）：



```python
import json

# 创建数据结构
data = {
    "check_item": "formula_alignment",
    "status": "warning",
    "error_type": "编号错配 / 符号疑似缺失",
    "description": "正文第3页第2段引用了‘公式(4)’，但检测到对应的实际公式编号为‘公式(5)’。"
}

# 转换为JSON字符串
json_data = json.dumps(data, ensure_ascii=False, indent=4)

# 输出JSON字符串
print(json_data)
```

#### 【实验图表数据一致性交叉比对模块】需求规格
##### 功能概述
打破传统文本审查的死角，提取论文插图（折线图、柱状图、表格）中的关键视觉文字/数字，与正文描述进行逻辑一致性核对，拦截“图文不符”的学术低级错误。

##### 业务逻辑流程（Data Flow）：
    1. **切片与定位（MinerU）**：MinerU 识别出论文中的 Image 元素，提取图题（Caption，如“图3：不同算法的准确率对比”），并精确定位正文中提及“图3”或“Fig. 3”的关联段落。
    2. **视觉解析（PaddleOCR-VL）**：将图3的图片裁剪并输入给 PaddleOCR-VL，利用其强鲁棒性识别图表内部的视觉文字（如坐标轴数值、图例标签、曲线拐点标注）。
    3. **多模态对齐（LLM决策）**：Agent 将“正文提取段落”与“PaddleOCR-VL 提取的图表文字”共同输入给下游大模型，核对逻辑。

##### 输入与输出（I/O）：
    1. **输入**：包含实验图表的 PDF。
    2. **输出（JSON/前端展示）：**



```markdown
- **check_item**: chart_text_consistency
- **status**: fail
- **error_type**: 图文数据矛盾
- **location**: Figure 3 & Page 5 Paragraph 3
- **description**: 正文描述称‘该算法使准确率提升至 95%’，但 PaddleOCR-VL 提取 Figure 3 折线图最高点数值实际为 85%，存在显著逻辑矛盾。
```

####  功能需求矩阵  
| **功能模块** | **优先级 (P0/P1)** | **核心解决痛点** | **依赖底层工具** | **PM 关键可量化指标 (KPI)** |
| --- | --- | --- | --- | --- |
| **公式编号及完整性校验** | P0 | 符号破损、公式编号断档或错配 | MinerU + LLM | 公式提取完整率 > 95%<br/>编号错配拦截率 > 90% |
| **图文数据一致性审计** | P0 | 核心结论“图文不符”、实验数据造假隐患 | MinerU + PaddleOCR-VL + LLM | 图表文字识别率 > 92%<br/>矛盾数据召回率 (Recall) > 85% |


###  策略工程与提示词设计  
#### 多模态审查策略规则定义
##### 规则一：单位统一性
判定逻辑：比对 PaddleOCR-VL 识别到的图表坐标轴/图例单位（如 v { m/s}）与正文、表格中提及的单位。若出现不一致（如正文写了{km/h}），触发 Warning。

##### 规则二：语言纯净度
判定逻辑：检索 PaddleOCR-VL 提取的图表文本字符集，若目标期刊为英文期刊，一旦检测到任何中文字符（常见的如“时间”、“误差”未翻译），触发 High Risk 报错。

##### 规则三：跨模态参数定义
判定逻辑：提取图表和公式中的特殊数学符号（alpha, \beta, \gamma），反向检索 MinerU 提取的正文 Markdown。若该符号在正文上下文 500 字内未出现“where alpha denotes...”等定义描述，触发 Warning。

##### 规则四：全局参数一致性
判定逻辑：Agent 构建全局“参数字典”。如果在第一章中定义 V代表“体积（Volume）”，但在第四章图表中 V 被用来代表“电压（Voltage）”且未作重新声明，触发 Logic Error。

#### 多模态审查 Agent 核心 System Prompt 蓝图
```python
import json
from collections import defaultdict

# 假设已经从PaddleOCR-VL获取了图表中的文字信息
def get_chart_texts():
    # 返回形式为{"Figure 1": "text content", ...}的字典
    return {"Figure 1": "Time (s)", "Figure 2": "Distance (m)"}

# 从MinerU接收论文正文Markdown文本
def load_paper_markdown():
    with open('paper.md', 'r', encoding='utf-8') as file:
        return file.read()

# 检查英文纯度
def check_english_purity(text):
    for char in text:
        if u'\u4e00' <= char <= u'\u9fff':
            return False
    return True

# 示例函数：检查单位一致性
def check_units_consistency(paper_text, chart_texts):
    units_in_paper = extract_units_from_text(paper_text)
    issues = []
    for figure, text in chart_texts.items():
        for unit in extract_units_from_text(text):
            if unit not in units_in_paper:
                issues.append({
                    "module": "单位合规",
                    "severity": "Warning",
                    "location": f"{figure}",
                    "finding": f"图表 {figure} 中使用的单位 {unit} 未在正文中找到。",
                    "suggestion": "请确认是否需要添加或修正相关描述。"
                })
    return issues

# 提取单位（简化版）
def extract_units_from_text(text):
    # 这里只是一个非常基础的例子
    possible_units = ['s', 'min', 'm', 'km']
    found_units = [u for u in possible_units if u in text]
    return found_units

# 参数定义检查等其他模块略过...

if __name__ == "__main__":
    paper_text = load_paper_markdown()
    chart_texts = get_chart_texts()
    
    # 初始化问题列表
    compliance_issues = []

    # 英文纯度检查
    for figure, text in chart_texts.items():
        if not check_english_purity(text):
            compliance_issues.append({
                "module": "语言规范",
                "severity": "High",
                "location": f"{figure}",
                "finding": f"图表 {figure} 中包含非英文字符。",
                "suggestion": "请确保所有图表仅使用英文标签。"
            })

    # 单位一致性检查
    compliance_issues += check_units_consistency(paper_text, chart_texts)

    # 更多合规性检查...
    
    # 输出结果
    print(json.dumps(compliance_issues, ensure_ascii=False, indent=2))
```

###  效果评测与 Benchmark 设计  
 为了证明测试集的严谨性，将 100 份测试样本的来源定义如下：  

####  混合测试集构建方案  
1.  **合成基座  **
    1. **操作方法：**利用 GPT-4 批量生成 80 段理工科论文的 Markdown 文本。在生成时，通过 Prompt 注入特定错误。例如：“生成一段关于电池寿命的实验描述，正文写‘循环 500 次后留存率 92%’，但同时生成一段配套的表格 Markdown 数据，将留存率故意写成 82%”。
    2. **目的：**快速对齐大模型的长文本逻辑推理边界，跑通基本盘。
2.  黄金变异集  
    1. **操作方法：**下载 20 篇开源（Open Access）的真实 IEEE/Elsevier 英文论文 PDF。
    2. **图表污染：**使用 Python 的 `matplotlib` 重新画图，或用图片工具修改原论文插图，故意把坐标轴单位从 m改成 s，或者在图片角落里留下中文字符“图3 结果”。
    3. 文档重组：故意把原 PDF 中的公式 (3) 的右侧编号删掉，看 MinerU 解析后 Agent 能否捕捉。
    4. **目的：**作为“高难度期末考试题”，用来测试 MinerU 极端排版解析力和 PaddleOCR-VL 的图像识别抗噪能力。

####  测试集数据集分布表  
| **错误类别** | **注入手段 (A/B)** | **样本数量** | **预期 Agent 拦截行为** |
| --- | --- | --- | --- |
| **语言纯净度漏洞** | 真实图表P上中文标签 | 20 篇 | PaddleOCR-VL 识别出中文字符，Agent 触发 High Risk 警告 |
| **单位不一致漏洞** | 合成图文矛盾单位 | 30 篇 | Agent 比对正文文本与图表字段，识别出单位冲突 |
| **参数未定义/断档** | 合成上下文缺失 | 30 篇 | Agent 检索全文未发现公式符号的 Grounding 声明 |
| **全逻辑图文矛盾** | 修改真实图表核心数据 | 20 篇 | 跨模态审计：指出图片趋势/数值与正文结论相反 |


####  AI PM 核心评测指标（KPIs）  
对于学术期刊初审来说，**漏报（把有严重逻辑错误的论文放过去了）是致命的**，这会导致期刊声誉受损；而**误报（论文没问题，系统却瞎报错）只会增加编辑复核的时间**。因此，我们的核心策略是：**宁错杀，勿漏过**。

在文档中定义以下三个量化指标：

+ **缺陷召回率（Recall）：＞ 95%**：测试集中一共有 100 个故意埋进去的错误，Agent 至少要揪出 95 个。
+ **精确率（Precision）：＞85%**：Agent 报出来的错误里，至少有 85% 是真正的错误，不能让编辑天天处理“狼来了”的假警报。
+ **单篇处理耗时（Latency）：＜30 秒/篇**：从 PDF 上传，经过 MinerU + PaddleOCR-VL + LLM 推理，到最后输出报告，必须在半分钟内完成（传统人工需要 20-30 分钟）。

###  用户体验与批注闭环设计  
#####  用户使用链路  
+ **Step 1：投递/导入**：期刊编辑（或作者）将原始论文 PDF 拖入系统（支持批量拖拽）。
+ **Step 2：多模态并行解析**：系统前端展示进度条，并拆解后台 Agent 工作流状态：

“正在进行学术布局解析...”正在通过审计插图文字...”“ 正在执行跨模态逻辑审计...” 

+ **Step 3：一键导出**：处理完成后，不展示复杂的网页图表，直接提供一个下载按钮：

#####  视觉批注规范  
| **错误严重度** | **高亮颜色** | **对应模块 ** | **PDF 批注框内呈现的内容示例** |
| --- | --- | --- | --- |
| **High Risk (致命错误)** | **红色 ** | 语言纯净度、图文全逻辑冲突  | **【SciGuard 语言审计】**：检测到英文期刊插图中混入中文字符“图 3 结果”，请彻底替换。 |
| **Warning (合规警告)** | **黄色 ** | 单位不统一、参数未定义  | **【SciGuard 逻辑审计】**：Figure 2 坐标轴单位为 $ms$，但正文第 3 段描述表述为 $s$，请核对实验数据。 |
| **Notice (格式优化)** | **蓝色** | 公式编号断档  | **【SciGuard 格式审计】**：正文引用了“公式 (3)”，但此处实际公式标签为 (4)，疑似编号错配。 |


#####  技术方案底座 
    1. MinerU 和 PaddleOCR-VL 在解析时，不仅要提取文字，还要输出该文字/图表在 PDF 中的物理坐标  

（第几页第几段第几行）

    2. 下游大模型（LLM）在发现错误时，需要将“错误类型”与“该元素对应的原始坐标 ID”一起打包返回。
    3. 后端利用 Python 的 `PyMuPDF` (fitz) 库，根据坐标直接在原始 PDF 上画出高亮矩形框，并写入对应的 `Annotation` 文本。




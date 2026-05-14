from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION_START
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


BASE_DIR = Path(__file__).parent
OUTPUT_PATH = BASE_DIR / "组号_组长姓名_DeepStudy日常学习辅助Agent_AI大作业报告_完成版.docx"


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_east_asia_font(run, font_name: str) -> None:
    r_pr = run._element.get_or_add_rPr()
    r_fonts = r_pr.rFonts
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.append(r_fonts)
    r_fonts.set(qn("w:eastAsia"), font_name)


def set_cell_text(cell, text: str, bold: bool = False, color: str | None = None) -> None:
    cell.text = ""
    paragraph = cell.paragraphs[0]
    run = paragraph.add_run(text)
    run.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    for p in cell.paragraphs:
        p.paragraph_format.space_after = Pt(0)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def style_table(table, header_fill: str = "D9EAF7") -> None:
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    for row_index, row in enumerate(table.rows):
        for cell in row.cells:
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.line_spacing = 1.15
                paragraph.paragraph_format.space_after = Pt(2)
                for run in paragraph.runs:
                    run.font.name = "宋体"
                    set_east_asia_font(run, "宋体")
                    run.font.size = Pt(10)
            if row_index == 0:
                set_cell_shading(cell, header_fill)
                for paragraph in cell.paragraphs:
                    for run in paragraph.runs:
                        run.bold = True


def set_default_fonts(document: Document) -> None:
    styles = document.styles
    normal = styles["Normal"]
    normal.font.name = "Times New Roman"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    normal.font.size = Pt(10.5)

    for style_name, font_size, color in [
        ("Title", 24, "1F4E79"),
        ("Heading 1", 16, "1F4E79"),
        ("Heading 2", 13, "2F75B5"),
        ("Heading 3", 11, "1F4E79"),
    ]:
        style = styles[style_name]
        style.font.name = "Times New Roman"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        style.font.size = Pt(font_size)
        style.font.color.rgb = RGBColor.from_string(color)
        style.font.bold = True


def add_paragraph(document: Document, text: str = "", first_line: bool = True):
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.line_spacing = 1.25
    paragraph.paragraph_format.space_after = Pt(6)
    if first_line:
        paragraph.paragraph_format.first_line_indent = Pt(21)
    run = paragraph.add_run(text)
    run.font.name = "Times New Roman"
    set_east_asia_font(run, "宋体")
    run.font.size = Pt(10.5)
    return paragraph


def add_bullets(document: Document, items: list[str]) -> None:
    for item in items:
        p = document.add_paragraph(style="List Bullet")
        p.paragraph_format.line_spacing = 1.2
        p.paragraph_format.space_after = Pt(3)
        run = p.add_run(item)
        run.font.name = "Times New Roman"
        set_east_asia_font(run, "宋体")
        run.font.size = Pt(10.5)


def add_code_block(document: Document, text: str) -> None:
    table = document.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    cell = table.cell(0, 0)
    set_cell_shading(cell, "F2F6FA")
    cell.text = text
    for paragraph in cell.paragraphs:
        paragraph.paragraph_format.space_after = Pt(0)
        for run in paragraph.runs:
            run.font.name = "Consolas"
            set_east_asia_font(run, "微软雅黑")
            run.font.size = Pt(9)


def add_cover(document: Document) -> None:
    for _ in range(3):
        document.add_paragraph()

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("人工智能应用与实践")
    run.bold = True
    run.font.size = Pt(22)
    run.font.color.rgb = RGBColor.from_string("1F4E79")
    set_east_asia_font(run, "黑体")

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run("AI 大作业实验报告")
    run.bold = True
    run.font.size = Pt(24)
    run.font.color.rgb = RGBColor.from_string("1F4E79")
    set_east_asia_font(run, "黑体")

    document.add_paragraph()
    topic = document.add_paragraph()
    topic.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = topic.add_run("课题名称：基于 LangChain 和 DeepSeek API 的日常学习辅助 Agent")
    run.bold = True
    run.font.size = Pt(15)
    set_east_asia_font(run, "黑体")

    document.add_paragraph()
    info_table = document.add_table(rows=5, cols=2)
    info_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    rows = [
        ("系统名称", "DeepStudy 日常学习辅助 Agent"),
        ("组号", "请填写"),
        ("组长姓名 / 学号 / 班级", "请填写"),
        ("组员姓名 / 学号 / 班级", "请填写"),
        ("完成时间", "2026 年 5 月"),
    ]
    for row, (key, value) in zip(info_table.rows, rows):
        set_cell_text(row.cells[0], key, bold=True, color="1F4E79")
        set_cell_text(row.cells[1], value)
        set_cell_shading(row.cells[0], "D9EAF7")
    style_table(info_table, "D9EAF7")

    for _ in range(5):
        document.add_paragraph()
    footer = document.add_paragraph()
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer.add_run("电子与计算机工程学院\nSchool of Electronic & Computer Engineering\n2025-2026 学年 第二学期")
    run.font.size = Pt(11)
    set_east_asia_font(run, "宋体")
    document.add_page_break()


def add_task_section(document: Document) -> None:
    document.add_heading("大作业任务说明", level=1)
    add_paragraph(
        document,
        "本项目围绕校园课程复习场景，设计并实现一个基于 LangChain 和 DeepSeek API 的日常学习辅助 Agent。"
        "系统聚焦学生在复习过程中反复说明背景、课件查找效率低、错题难以持续整理、计划执行缺少跟踪等痛点，"
        "通过大模型工具调用、本地状态存储、课程资料解析和向量检索等技术，实现可交互、可记忆、可执行的学习辅助系统。",
    )

    table = document.add_table(rows=1, cols=3)
    hdr = table.rows[0].cells
    hdr[0].text = "教师要求"
    hdr[1].text = "本项目对应实现"
    hdr[2].text = "完成情况"
    rows = [
        ("需求分析", "聚焦期末/考研复习中的课程计划、答疑、课件检索和错题整理问题。", "已完成"),
        ("功能设计", "定义 /profile、/plan、/checkin、/mistake、/import、/courseqa、/web 等清晰输入与输出。", "已完成"),
        ("模型集成", "使用 DeepSeek API 作为大语言模型，并通过 LangChain 统一调用。", "已完成"),
        ("Agent 感知", "解析自然语言、指令、课程名、日期、文件路径、URL、飞书消息等输入。", "已完成"),
        ("Agent 决策", "规则指令优先，普通问题由 LangChain Agent 选择工具。", "已完成"),
        ("Agent 执行", "生成回答、写入 JSON、保存文件、导入课件、检索资料、回复飞书消息。", "已完成"),
        ("交互实现", "提供命令行、Streamlit、FastAPI 和飞书机器人接入。", "已完成"),
    ]
    for row_data in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row_data):
            cells[i].text = value
    style_table(table)
    document.add_page_break()


def add_static_toc(document: Document) -> None:
    document.add_heading("目录", level=1)
    toc_items = [
        "第一章 背景和项目目标",
        "1.1 项目概述",
        "1.2 校园学习痛点与应用场景",
        "1.3 本项目主要工作内容",
        "第二章 相关技术基础",
        "2.1 LangChain Agent 与工具调用",
        "2.2 DeepSeek API 模型集成",
        "2.3 RAG 与本地向量检索",
        "2.4 开发平台与开发工具",
        "第三章 系统设计与数据处理",
        "3.1 系统总体架构",
        "3.2 项目目录结构",
        "3.3 本地状态数据设计",
        "3.4 课程资料解析与预处理",
        "第四章 Agent 核心功能实现与测试",
        "4.1 Agent 感知、决策、执行、交互流程",
        "4.2 核心功能实现",
        "4.3 系统运行示例",
        "4.4 测试结果与问题优化",
        "第五章 总结与展望",
        "附录 1 团队成员",
        "附录 2 项目计划任务分解表",
    ]
    for item in toc_items:
        p = document.add_paragraph(item)
        p.paragraph_format.left_indent = Pt(18 if item[0].isdigit() else 0)
        p.paragraph_format.space_after = Pt(2)
    document.add_page_break()


def add_chapter_one(document: Document) -> None:
    document.add_heading("第一章 背景和项目目标", level=1)
    document.add_heading("1.1 项目概述", level=2)
    add_paragraph(
        document,
        "DeepStudy 是一个面向校园日常学习与复习场景的智能学习辅助 Agent。系统以 Python 为主要开发语言，"
        "使用 LangChain 构建 Agent 工具调用流程，使用 DeepSeek API 完成自然语言生成，并结合本地文件、JSON 状态数据、"
        "课程资料解析和向量检索实现持续学习辅助。用户可以通过命令行、Streamlit 页面或飞书机器人输入学习问题，"
        "系统根据问题类型自动选择知识点解释、学习计划生成、题目解析、本地文档问答、课程资料问答等工具。",
    )
    add_paragraph(
        document,
        "与普通聊天机器人相比，本项目更强调 Agent 的状态记忆和执行能力。系统能够保存课程档案、记录复习进度、整理错题、"
        "导入 Word/PDF/PPT 课件并基于资料来源回答问题，还可以在飞书中接收消息、文件和提醒任务，体现了从简单问答向学习任务管理助手的扩展。",
    )

    document.add_heading("1.2 校园学习痛点与应用场景", level=2)
    add_bullets(
        document,
        [
            "复习计划缺少背景记忆：学生每次制定计划都需要重复说明课程、考试日期、薄弱点和目标分数。",
            "课程资料查找效率低：老师课件通常分散在 Word、PDF、PPT 和聊天文件中，难以及时定位知识点。",
            "错题整理不连续：错题记录分散，缺少自动归纳错误原因和补救练习的能力。",
            "学习进度缺少反馈：完成了哪些专题、哪些薄弱点未复习、明天应该做什么不够清晰。",
            "交互入口单一：如果只能在命令行使用，不利于日常使用和课堂演示，因此需要 Web 页面和聊天平台接入。",
        ],
    )

    document.add_heading("1.3 本项目主要工作内容", level=2)
    add_bullets(
        document,
        [
            "完成 DeepStudy 项目结构搭建，包含 main.py、agent_service.py、streamlit_app.py、api_server.py、README.md 和 requirements.txt。",
            "实现 LangChain Agent 工具体系，支持知识点解释、学习计划、题目解析、本地文档问答、本地文件总结和联网搜索。",
            "实现学习档案、考试倒计时、复习进度、错题本等本地状态管理功能。",
            "实现课程资料导入，支持 PDF、PPTX、DOCX、TXT、MD 和常见代码文件解析。",
            "实现轻量级本地向量索引，支持基于课程资料的检索增强问答，并输出引用来源。",
            "实现命令行、Streamlit、FastAPI 和飞书机器人接入，增强系统展示和实际使用能力。",
        ],
    )


def add_chapter_two(document: Document) -> None:
    document.add_heading("第二章 相关技术基础", level=1)
    document.add_heading("2.1 LangChain Agent 与工具调用", level=2)
    add_paragraph(
        document,
        "LangChain 是用于构建大语言模型应用的开发框架。本项目使用 LangChain 的 Tool、Prompt、AgentExecutor 等能力，"
        "把知识点解释、学习计划生成、题目解析、本地文档问答、本地文件总结、联网搜索等功能封装为工具。"
        "当用户直接输入自然语言问题时，Agent 会根据工具描述和用户意图选择合适工具执行。",
    )
    add_code_block(
        document,
        "用户输入 -> Agent Prompt -> 工具选择 -> 工具执行 -> DeepSeek 生成回复 -> 保存对话记录",
    )

    document.add_heading("2.2 DeepSeek API 模型集成", level=2)
    add_paragraph(
        document,
        "DeepSeek API 是本项目的大语言模型服务。系统通过 .env 文件配置 DEEPSEEK_API_KEY 和 DEEPSEEK_MODEL，"
        "在 create_llm() 中创建 ChatDeepSeek 对象。所有需要自然语言生成的模块，如学习计划、错题分析、课程资料问答、网页总结等，"
        "都复用这一模型接口，从而保证模型调用方式统一、代码结构清晰。",
    )

    document.add_heading("2.3 RAG 与本地向量检索", level=2)
    add_paragraph(
        document,
        "RAG 即检索增强生成。系统在导入课程资料后，先解析文件正文，再切分成文本片段，并将片段转换为轻量向量保存在 data/vector_index.json 中。"
        "当用户提出课程资料问题时，系统把问题也转换为向量，计算余弦相似度，取最相关片段作为上下文传给 DeepSeek，最后生成带引用来源的回答。"
    )
    table = document.add_table(rows=1, cols=4)
    table.rows[0].cells[0].text = "阶段"
    table.rows[0].cells[1].text = "输入"
    table.rows[0].cells[2].text = "处理"
    table.rows[0].cells[3].text = "输出"
    rows = [
        ("资料导入", "PDF/PPTX/DOCX/TXT", "解析文本并清洗", "课程文本"),
        ("文本切片", "课程文本", "按长度切分并保留来源", "资料片段"),
        ("向量化", "资料片段", "分词、哈希向量、归一化", "向量索引"),
        ("检索问答", "用户问题", "相似度排序 + LLM 生成", "带来源回答"),
    ]
    for row_data in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row_data):
            cells[i].text = value
    style_table(table)

    document.add_heading("2.4 开发平台与开发工具", level=2)
    table = document.add_table(rows=1, cols=3)
    table.rows[0].cells[0].text = "工具/框架"
    table.rows[0].cells[1].text = "用途"
    table.rows[0].cells[2].text = "在项目中的作用"
    rows = [
        ("Python", "主要开发语言", "实现 Agent、文件处理、接口服务和本地状态管理"),
        ("LangChain", "Agent 框架", "封装工具并完成自动工具选择"),
        ("DeepSeek API", "大模型服务", "生成计划、解释、解析、总结和问答结果"),
        ("FastAPI", "接口服务", "提供 /chat 与 /feishu/webhook 消息接口"),
        ("Streamlit", "Web 界面", "提供简易可视化交互页面"),
        ("python-docx / pypdf / python-pptx", "文档解析", "读取 Word、PDF、PPT 课程资料"),
        ("JSON 文件", "本地存储", "保存学习档案、进度、错题、向量索引和提醒记录"),
    ]
    for row_data in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row_data):
            cells[i].text = value
    style_table(table)


def add_chapter_three(document: Document) -> None:
    document.add_heading("第三章 系统设计与数据处理", level=1)
    document.add_heading("3.1 系统总体架构", level=2)
    add_paragraph(
        document,
        "DeepStudy 采用分层架构设计。用户输入首先进入交互层，再由输入解析层识别指令、课程、日期、文件路径或 URL；"
        "随后决策层根据规则或 LangChain Agent 选择工具；执行层调用本地状态存储、课程资料库、网页搜索和 DeepSeek API；"
        "最后输出自然语言结果，并写入对话记录或本地文件。",
    )
    add_code_block(
        document,
        "命令行 / Streamlit / 飞书\n"
        "        ↓\n"
        "输入解析层：指令、课程名、日期、路径、URL\n"
        "        ↓\n"
        "决策层：规则分发 + LangChain Agent 工具选择\n"
        "        ↓\n"
        "执行层：DeepSeek API、本地 JSON、课程资料解析、向量检索、网页搜索\n"
        "        ↓\n"
        "输出层：自然语言回复、引用来源、对话记录、本地文件",
    )

    document.add_heading("3.2 项目目录结构", level=2)
    add_code_block(
        document,
        "learning-agent/\n"
        "|-- data/                 学习档案、进度、错题、向量索引、提醒记录\n"
        "|-- docs/                 本地问答资料\n"
        "|-- materials/            课程资料库\n"
        "|-- history/              对话记录和飞书事件日志\n"
        "|-- outputs/              自动生成的 Markdown 文档\n"
        "|-- main.py               CLI 主程序和核心功能\n"
        "|-- agent_service.py      统一消息服务层\n"
        "|-- streamlit_app.py      Streamlit 简易界面\n"
        "|-- api_server.py         FastAPI 与飞书接口\n"
        "|-- requirements.txt      项目依赖\n"
        "|-- README.md             使用说明",
    )

    document.add_heading("3.3 本地状态数据设计", level=2)
    table = document.add_table(rows=1, cols=3)
    table.rows[0].cells[0].text = "文件"
    table.rows[0].cells[1].text = "保存内容"
    table.rows[0].cells[2].text = "作用"
    rows = [
        ("data/profiles.json", "课程名、考试日期、当前水平、薄弱点、每日可学时间、目标分数", "让 /plan 自动读取背景"),
        ("data/progress.json", "每日打卡和已完成专题", "支持 /progress 生成进度反馈"),
        ("data/mistakes.json", "错题描述、错误原因、知识点、补救练习", "形成可复盘错题本"),
        ("data/vector_index.json", "课程资料片段、来源、片段编号、向量", "支持课程资料检索问答"),
        ("history/chat_history.txt", "用户问题、工具选择、Agent 回答", "保存交互记录，便于展示"),
        ("data/reminders.json", "飞书提醒任务和状态", "支持定时提醒"),
    ]
    for row_data in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row_data):
            cells[i].text = value
    style_table(table)

    document.add_heading("3.4 课程资料解析与预处理", level=2)
    add_paragraph(
        document,
        "系统支持导入单个文件或整个文件夹。导入时先判断路径类型，再筛选支持的扩展名，复制到 materials/课程名/ 目录下。"
        "不同格式使用不同解析方式：PDF 使用 pypdf 提取页面文本；DOCX 使用 python-docx 读取段落和表格；PPTX 使用 python-pptx 读取幻灯片文本；"
        "TXT、MD 和代码文件直接按文本读取。解析后的正文会进行空白清洗、切片和向量化。",
    )

    document.add_heading("3.5 向量索引构建", level=2)
    add_paragraph(
        document,
        "本项目为了适合课程作业展示，未引入复杂外部向量数据库，而是实现了轻量级 JSON 向量索引。"
        "系统将中文字符、英文单词和数字转为 token，再使用哈希方式映射到固定维度向量，并进行 L2 归一化。"
        "检索时通过余弦相似度排序，选取最相关的若干资料片段作为上下文。该方案部署简单，便于理解 RAG 的核心流程。",
    )


def add_chapter_four(document: Document) -> None:
    document.add_heading("第四章 Agent 核心功能实现与测试", level=1)
    document.add_heading("4.1 Agent 感知、决策、执行、交互流程", level=2)
    table = document.add_table(rows=1, cols=4)
    headers = ["阶段", "实现内容", "代码位置", "示例"]
    for i, header in enumerate(headers):
        table.rows[0].cells[i].text = header
    rows = [
        ("感知", "解析指令、课程名、日期、文件路径、URL、飞书消息和文件事件", "main.py / api_server.py", "/plan 高等数学"),
        ("决策", "指令走规则分发；自然语言问题交给 LangChain Agent 选择工具", "run_local_command / run_auto_agent", "总结一下上次文件"),
        ("执行", "调用 DeepSeek、读写 JSON、导入资料、建立索引、发送飞书消息", "各功能处理函数", "写入 profiles.json"),
        ("交互", "CLI、Streamlit、FastAPI、飞书机器人", "main.py / streamlit_app.py / api_server.py", "飞书发送 Word 文档"),
    ]
    for row_data in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row_data):
            cells[i].text = value
    style_table(table)

    document.add_heading("4.2 核心功能实现", level=2)
    table = document.add_table(rows=1, cols=4)
    headers = ["功能", "输入示例", "处理逻辑", "输出结果"]
    for i, header in enumerate(headers):
        table.rows[0].cells[i].text = header
    rows = [
        ("学习档案", "/profile 高等数学 考试日期=2026-05-13", "提取课程背景并写入 profiles.json", "保存课程状态"),
        ("学习计划", "/plan 高等数学", "读取档案、进度、错题并调用 DeepSeek", "倒计时复习计划"),
        ("复习打卡", "/checkin 高等数学 今天完成了极限", "解析完成内容并写入 progress.json", "进度更新提示"),
        ("错题本", "/mistake 高数 洛必达法则 用错条件", "调用模型分析错误类型并保存", "错题整理与练习建议"),
        ("课程资料导入", "/import 高等数学 课件路径", "复制文件、解析正文、建立向量索引", "导入数量和片段数"),
        ("课程资料问答", "/courseqa 高等数学 极限定义", "检索相关片段并生成答案", "带引用来源回答"),
        ("联网搜索", "/web URL 或关键词", "读取网页或搜索结果并总结", "联网增强回答"),
        ("飞书文件问答", "发送 Word 后回复总结知识点", "下载文件、解析、记忆最近文件并回答", "文档知识点总结"),
    ]
    for row_data in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row_data):
            cells[i].text = value
    style_table(table)

    document.add_heading("4.3 系统运行示例", level=2)
    add_code_block(
        document,
        "示例 1：创建学习档案\n"
        "/profile 高等数学 考试日期=2026-05-13 当前水平=中等偏弱 薄弱点=极限,积分应用,级数 每日可学=2小时 目标=80分\n"
        "输出：已保存《高等数学》学习档案。\n\n"
        "示例 2：生成复习计划\n"
        "/plan 高等数学\n"
        "输出：根据考试日期、薄弱点和目标分数生成 8 天倒计时计划。\n\n"
        "示例 3：课程资料问答\n"
        "飞书发送 深度学习文本分类_LSTM垃圾短信分类实验报告.docx\n"
        "回复：总结一下知识点\n"
        "输出：LSTM 文本分类实验知识点总结，并标注来源文件。",
    )

    document.add_heading("4.4 测试结果与问题优化", level=2)
    table = document.add_table(rows=1, cols=4)
    headers = ["测试项", "测试方法", "结果", "优化措施"]
    for i, header in enumerate(headers):
        table.rows[0].cells[i].text = header
    rows = [
        ("CLI 指令", "运行 python main.py 并输入各类 / 指令", "功能正常", "增加蓝色欢迎界面和 /help 提示"),
        ("学习档案", "创建高等数学档案后调用 /plan", "能够自动读取背景", "加入日期解析和倒计时"),
        ("资料导入", "导入 DOCX、PPTX、PDF 文件", "能够解析并建立索引", "回答中加入引用来源"),
        ("Streamlit", "运行 start_streamlit.bat", "页面可交互", "增加学习档案、资料库、运行记录页面"),
        ("FastAPI", "调用 /chat 接口", "返回 JSON 结果", "抽取 agent_service.py 复用逻辑"),
        ("飞书接入", "Cloudflare Tunnel + 飞书事件回调", "可收发消息和文件", "增加消息去重、过期消息忽略、最近文件记忆"),
        ("提醒功能", "发送三分钟后提醒我复习高数", "到时主动提醒", "使用 reminders.json 和后台线程管理任务"),
    ]
    for row_data in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row_data):
            cells[i].text = value
    style_table(table)

    document.add_heading("4.5 模型与参数优化", level=2)
    add_paragraph(
        document,
        "本项目的优化重点不在传统分类模型调参，而在 Agent 工具选择准确性、提示词质量和检索上下文质量。"
        "主要优化包括：明确工具描述，减少 Agent 误选工具；为课程资料问答加入引用来源，降低幻觉风险；"
        "为飞书事件增加 message_id 去重和过期消息过滤，避免重复回复旧消息；为本地文件总结增加 Markdown 写入能力；"
        "为课程资料检索增加文本切片、来源记录和相似度排序。",
    )

    document.add_heading("4.6 本章小结", level=2)
    add_paragraph(
        document,
        "本章从 Agent 四阶段、核心功能、运行示例和测试优化等角度说明了 DeepStudy 的实现过程。"
        "实验结果表明，系统能够围绕校园学习场景完成问题理解、工具选择、状态读写、资料检索和自然语言生成，"
        "基本满足课程大作业对 AI Agent 感知、决策、执行和交互实现的要求。",
    )


def add_chapter_five(document: Document) -> None:
    document.add_heading("第五章 总结与展望", level=1)
    document.add_heading("5.1 项目总结", level=2)
    add_paragraph(
        document,
        "本项目完成了一个基于 LangChain 和 DeepSeek API 的日常学习辅助 Agent。系统以课程复习为核心场景，"
        "实现了学习档案、倒计时计划、复习进度、错题本、知识点解释、题目解析、本地文档问答、课程资料导入、"
        "PDF/PPT/Word 课件解析、向量检索问答、联网搜索、Streamlit 界面、FastAPI 接口和飞书机器人接入等功能。"
    )
    add_paragraph(
        document,
        "通过本项目，掌握了大模型应用开发的基本流程，包括需求分析、Agent 工具设计、模型 API 集成、状态存储、"
        "文件解析、检索增强生成和多端交互。系统虽然属于课程作业级别，但已经具备从普通问答机器人向具备状态记忆和任务执行能力的学习 Agent 演进的特征。",
    )

    document.add_heading("5.2 遇到的问题与解决方法", level=2)
    table = document.add_table(rows=1, cols=3)
    headers = ["问题", "原因分析", "解决方法"]
    for i, header in enumerate(headers):
        table.rows[0].cells[i].text = header
    rows = [
        ("Windows 环境变量设置失败", "cmd 不支持 Linux 风格的 KEY=value 写法", "使用 .env 文件统一管理密钥"),
        ("本地文件不能写入桌面", "路径权限和运行环境不一致", "增加桌面优先、失败后保存到 outputs/ 的策略"),
        ("飞书 Word 文件无法识别", "文件消息不是 text 类型，且需要下载权限", "增加 file 事件处理、文件下载和权限提示"),
        ("飞书重复回复", "事件回调可能重试或补发旧事件", "增加 message_id 去重和过期消息忽略"),
        ("本地资料回答缺少来源", "原始文档问答只返回自然语言", "课程资料索引中保留 source 和 chunk_id"),
    ]
    for row_data in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row_data):
            cells[i].text = value
    style_table(table)

    document.add_heading("5.3 后续展望", level=2)
    add_bullets(
        document,
        [
            "将轻量 JSON 向量索引升级为 FAISS、Chroma 或 Milvus，提高大规模资料检索效率。",
            "增加用户登录和多课程空间，实现更完整的个人学习档案管理。",
            "增加课程日历和自动提醒，将复习计划拆解为可执行待办任务。",
            "支持微信、QQ、钉钉等更多聊天平台，但需要考虑平台接口权限和合规限制。",
            "增加前端可视化看板，展示复习进度、错题分布、资料引用次数和学习时间统计。",
            "引入更精细的权限控制，避免 Agent 对本地文件执行危险操作。",
        ],
    )


def add_appendices(document: Document) -> None:
    document.add_page_break()
    document.add_heading("附录 1 团队成员", level=1)
    table = document.add_table(rows=4, cols=4)
    headers = ["角色", "姓名", "学号", "班级"]
    for i, header in enumerate(headers):
        table.rows[0].cells[i].text = header
    rows = [
        ("组长", "请填写", "请填写", "请填写"),
        ("组员 1", "请填写", "请填写", "请填写"),
        ("组员 2", "请填写", "请填写", "请填写"),
    ]
    for row_data, row in zip(rows, table.rows[1:]):
        for i, value in enumerate(row_data):
            row.cells[i].text = value
    style_table(table)

    document.add_heading("附录 2 项目计划任务分解表", level=1)
    table = document.add_table(rows=1, cols=4)
    headers = ["任务名称", "执行人", "具体工作内容", "完成情况"]
    for i, header in enumerate(headers):
        table.rows[0].cells[i].text = header
    rows = [
        ("需求分析", "请填写", "分析校园学习痛点，确定日常学习辅助 Agent 课题。", "已完成"),
        ("项目初始化", "请填写", "创建 Python 项目结构、requirements.txt、README.md 和 main.py。", "已完成"),
        ("Agent 工具开发", "请填写", "实现知识点解释、计划生成、题目解析、本地文档问答等 LangChain 工具。", "已完成"),
        ("学习状态模块", "请填写", "实现学习档案、日期识别、进度追踪和错题本。", "已完成"),
        ("资料解析与检索", "请填写", "实现 PDF/PPT/Word 解析、文本切片和本地向量索引。", "已完成"),
        ("交互界面", "请填写", "实现 CLI 菜单、Streamlit 简易页面和对话记录保存。", "已完成"),
        ("FastAPI 接口", "请填写", "实现 /chat 与 /feishu/webhook 消息接口。", "已完成"),
        ("飞书接入", "请填写", "实现飞书文本、文件、提醒、去重和过期消息处理。", "已完成"),
        ("测试优化", "请填写", "修复文件导入、写入本地文件、飞书重复回复等问题。", "已完成"),
        ("报告撰写", "请填写", "整理系统架构、功能实现、测试结果和总结展望。", "已完成"),
    ]
    for row_data in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row_data):
            cells[i].text = value
    style_table(table)


def add_headers_footers(document: Document) -> None:
    for section in document.sections:
        section.top_margin = Cm(2.4)
        section.bottom_margin = Cm(2.2)
        section.left_margin = Cm(2.5)
        section.right_margin = Cm(2.5)
        header = section.header.paragraphs[0]
        header.text = "DeepStudy 日常学习辅助 Agent 实验报告"
        header.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in header.runs:
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor.from_string("666666")
            set_east_asia_font(run, "宋体")
        footer = section.footer.paragraphs[0]
        footer.text = "人工智能应用与实践 AI 大作业"
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in footer.runs:
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor.from_string("666666")
            set_east_asia_font(run, "宋体")


def build() -> None:
    document = Document()
    set_default_fonts(document)
    add_headers_footers(document)
    add_cover(document)
    add_task_section(document)
    add_static_toc(document)
    add_chapter_one(document)
    add_chapter_two(document)
    add_chapter_three(document)
    add_chapter_four(document)
    add_chapter_five(document)
    add_appendices(document)
    document.save(OUTPUT_PATH)
    print(OUTPUT_PATH)


if __name__ == "__main__":
    build()

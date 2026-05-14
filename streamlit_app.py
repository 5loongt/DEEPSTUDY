from __future__ import annotations

from pathlib import Path
from html import escape

import streamlit as st

from agent_service import get_service, reset_service
from api_key_manager import delete_api_key, get_status, set_api_key
import main as core


st.set_page_config(
    page_title="DeepStudy",
    page_icon="D",
    layout="wide",
    initial_sidebar_state="expanded",
)


def apply_theme() -> None:
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Kalam:wght@400;700&family=Patrick+Hand&display=swap');

        :root {
            --ds-paper: #fdfbf7;
            --ds-ink: #2d2d2d;
            --ds-muted: #e5e0d8;
            --ds-red: #ff4d4d;
            --ds-blue: #2d5da1;
            --ds-yellow: #fff9c4;
            --ds-white: #ffffff;
            --ds-wobbly: 255px 15px 225px 15px / 15px 225px 15px 255px;
            --ds-wobbly-md: 18px 255px 22px 225px / 225px 18px 255px 22px;
            --ds-shadow: 4px 4px 0px 0px var(--ds-ink);
            --ds-shadow-lg: 8px 8px 0px 0px var(--ds-ink);
            --ds-shadow-soft: 3px 3px 0px 0px rgba(45, 45, 45, 0.14);
        }

        .stApp {
            background-color: var(--ds-paper);
            background-image:
                radial-gradient(var(--ds-muted) 1px, transparent 1px),
                linear-gradient(180deg, rgba(255,249,196,0.38), rgba(253,251,247,0.94));
            background-size: 24px 24px, 100% 100%;
            color: var(--ds-ink);
            font-family: "Patrick Hand", "Comic Sans MS", cursive;
        }

        section[data-testid="stSidebar"] {
            background:
                linear-gradient(90deg, rgba(45,45,45,0.08) 1px, transparent 1px),
                var(--ds-yellow);
            border-right: 3px solid var(--ds-ink);
            box-shadow: 6px 0 0 0 rgba(45,45,45,0.12);
        }

        section[data-testid="stSidebar"] * {
            color: var(--ds-ink) !important;
            font-family: "Patrick Hand", "Comic Sans MS", cursive !important;
        }

        section[data-testid="stSidebar"] .stCodeBlock,
        section[data-testid="stSidebar"] pre {
            background: rgba(255,255,255,0.68) !important;
            border: 2px dashed var(--ds-ink);
            border-radius: var(--ds-wobbly-md);
            box-shadow: var(--ds-shadow-soft);
        }

        .ds-sidebar-brand {
            position: relative;
            background: var(--ds-white);
            border: 3px solid var(--ds-ink);
            border-radius: var(--ds-wobbly);
            box-shadow: var(--ds-shadow);
            padding: .85rem .9rem;
            margin: .45rem 0 1rem 0;
            transform: rotate(-1deg);
        }

        .ds-sidebar-brand::after {
            content: "";
            position: absolute;
            right: 18px;
            top: -11px;
            width: 22px;
            height: 22px;
            border: 2px solid var(--ds-ink);
            border-radius: 50% 42% 55% 47% / 45% 56% 44% 54%;
            background: var(--ds-red);
            box-shadow: 2px 2px 0 0 var(--ds-ink);
        }

        .ds-sidebar-title {
            font-family: "Kalam", "Patrick Hand", cursive;
            font-size: 2rem;
            font-weight: 700;
            line-height: 1;
        }

        .ds-sidebar-note {
            font-size: 1.1rem;
            margin-top: .35rem;
        }

        .block-container {
            padding-top: 1.45rem;
            padding-bottom: 3.5rem;
            max-width: 1120px;
        }

        .ds-hero {
            position: relative;
            border: 3px solid var(--ds-ink);
            background: var(--ds-yellow);
            border-radius: var(--ds-wobbly);
            padding: 1.45rem 1.65rem 1.3rem;
            box-shadow: var(--ds-shadow-lg);
            margin: .5rem 0 1.75rem 0;
            transform: rotate(-0.35deg);
        }

        .ds-hero::before {
            content: "";
            position: absolute;
            top: -14px;
            left: 50%;
            width: 116px;
            height: 25px;
            background: rgba(229,224,216,0.78);
            border: 2px dashed rgba(45,45,45,0.42);
            transform: translateX(-50%) rotate(1.8deg);
        }

        .ds-kicker {
            display: inline-block;
            color: var(--ds-white);
            background: var(--ds-red);
            border: 2px solid var(--ds-ink);
            border-radius: 13px 255px 12px 225px / 225px 12px 255px 14px;
            box-shadow: 3px 3px 0 0 var(--ds-ink);
            padding: .1rem .55rem;
            font-weight: 700;
            font-size: 1rem;
            margin-bottom: .7rem;
            transform: rotate(1deg);
        }

        .ds-title {
            font-family: "Kalam", "Patrick Hand", cursive;
            font-size: clamp(2.45rem, 5vw, 4.6rem);
            line-height: 1.05;
            font-weight: 700;
            color: var(--ds-ink);
            margin: 0;
            letter-spacing: 0;
        }

        .ds-subtitle {
            color: var(--ds-ink);
            max-width: 760px;
            margin-top: .75rem;
            font-size: 1.28rem;
            line-height: 1.55;
        }

        .ds-card {
            position: relative;
            border: 3px solid var(--ds-ink);
            background: var(--ds-white);
            border-radius: var(--ds-wobbly-md);
            padding: 1rem 1.05rem;
            box-shadow: var(--ds-shadow);
            transition: transform 100ms ease, box-shadow 100ms ease;
        }

        .ds-card:hover,
        .ds-command:hover {
            transform: translate(2px, 2px) rotate(0.7deg);
            box-shadow: 2px 2px 0 0 var(--ds-ink);
        }

        .ds-tilt-left {
            transform: rotate(-1deg);
        }

        .ds-tilt-right {
            transform: rotate(1deg);
        }

        .ds-tape::before {
            content: "";
            position: absolute;
            top: -11px;
            left: 50%;
            width: 72px;
            height: 20px;
            transform: translateX(-50%) rotate(-2deg);
            background: rgba(229,224,216,0.72);
            border: 1px dashed rgba(45,45,45,0.36);
        }

        .ds-tack::before {
            content: "";
            position: absolute;
            top: -12px;
            left: 50%;
            width: 21px;
            height: 21px;
            transform: translateX(-50%);
            background: var(--ds-red);
            border: 2px solid var(--ds-ink);
            border-radius: 45% 55% 51% 49% / 54% 44% 56% 46%;
            box-shadow: 2px 2px 0 0 var(--ds-ink);
        }

        .ds-card-title {
            font-size: 1rem;
            color: rgba(45,45,45,0.72);
            margin-bottom: .3rem;
        }

        .ds-card-value {
            font-family: "Kalam", "Patrick Hand", cursive;
            font-size: 1.42rem;
            font-weight: 700;
            color: var(--ds-ink);
        }

        .ds-command-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
            gap: .65rem;
            margin: .6rem 0 1.1rem 0;
        }

        .ds-command {
            border: 2px solid var(--ds-ink);
            background: var(--ds-white);
            border-radius: var(--ds-wobbly-md);
            box-shadow: var(--ds-shadow-soft);
            padding: .72rem .78rem;
            transition: transform 100ms ease, box-shadow 100ms ease, background 100ms ease;
        }

        .ds-command:nth-child(2n) {
            transform: rotate(.7deg);
            background: #fff9c4;
        }

        .ds-command:nth-child(3n) {
            transform: rotate(-.7deg);
        }

        .ds-command code {
            color: var(--ds-blue);
            font-weight: 700;
            font-family: "Kalam", "Patrick Hand", cursive;
            font-size: 1.05rem;
        }

        .ds-command span {
            display: block;
            color: rgba(45,45,45,0.76);
            font-size: 1rem;
            margin-top: .28rem;
        }

        .ds-section-title {
            display: inline-block;
            font-family: "Kalam", "Patrick Hand", cursive;
            font-size: 1.7rem;
            font-weight: 700;
            color: var(--ds-ink);
            margin: 1rem 0 .7rem 0;
            text-decoration-line: underline;
            text-decoration-style: wavy;
            text-decoration-color: var(--ds-red);
            text-underline-offset: 6px;
        }

        .stButton > button,
        .stDownloadButton > button,
        button[kind="primary"] {
            min-height: 48px !important;
            border-radius: var(--ds-wobbly) !important;
            border: 3px solid var(--ds-ink) !important;
            background: var(--ds-white) !important;
            color: var(--ds-ink) !important;
            box-shadow: var(--ds-shadow) !important;
            font-family: "Patrick Hand", "Comic Sans MS", cursive !important;
            font-size: 1.18rem !important;
            font-weight: 700 !important;
            transition: transform 100ms ease, box-shadow 100ms ease, background 100ms ease !important;
        }

        .stButton > button:hover,
        .stDownloadButton > button:hover {
            background: var(--ds-red) !important;
            color: var(--ds-white) !important;
            transform: translate(2px, 2px) rotate(-1deg) !important;
            box-shadow: 2px 2px 0 0 var(--ds-ink) !important;
        }

        .stButton > button:active,
        .stDownloadButton > button:active {
            transform: translate(4px, 4px) !important;
            box-shadow: 0 0 0 0 var(--ds-ink) !important;
        }

        div[data-testid="stForm"] {
            background: rgba(255,255,255,0.92);
            border: 3px solid var(--ds-ink);
            border-radius: var(--ds-wobbly-md);
            padding: 1.05rem;
            box-shadow: var(--ds-shadow);
            transform: rotate(.25deg);
        }

        div[data-testid="stTabs"] button {
            font-weight: 700;
            font-family: "Patrick Hand", "Comic Sans MS", cursive !important;
            font-size: 1.18rem;
        }

        div[data-testid="stChatMessage"] {
            border: 2px solid var(--ds-ink);
            background: rgba(255,255,255,0.86);
            border-radius: var(--ds-wobbly-md);
            box-shadow: var(--ds-shadow-soft);
            padding: .55rem .75rem;
        }

        div[data-testid="stChatMessage"] [data-testid="chatAvatarIcon-user"],
        div[data-testid="stChatMessage"] [data-testid="chatAvatarIcon-assistant"],
        div[data-testid="stChatMessage"] div[data-testid="stAvatar"] {
            display: none !important;
        }

        div[data-testid="stChatMessage"]:nth-of-type(2n) {
            background: #fff9c4;
            transform: rotate(-.25deg);
        }

        .ds-speaker {
            display: inline-block;
            min-width: 42px;
            text-align: center;
            border: 2px solid var(--ds-ink);
            border-radius: 14px 255px 16px 225px / 225px 14px 255px 16px;
            box-shadow: 2px 2px 0 0 var(--ds-ink);
            color: var(--ds-white);
            font-family: "Kalam", "Patrick Hand", cursive;
            font-size: 1rem;
            font-weight: 700;
            padding: .08rem .42rem;
            margin: 0 .45rem .35rem 0;
            transform: rotate(-1deg);
        }

        .ds-speaker-user {
            background: var(--ds-red);
        }

        .ds-speaker-ai {
            background: #f59e0b;
        }

        div[data-testid="stTextInput"] input,
        div[data-testid="stTextArea"] textarea,
        div[data-testid="stChatInput"] textarea {
            border: 2px solid var(--ds-ink) !important;
            border-radius: var(--ds-wobbly-md) !important;
            background: var(--ds-white) !important;
            color: var(--ds-ink) !important;
            font-family: "Patrick Hand", "Comic Sans MS", cursive !important;
            font-size: 1.1rem !important;
            box-shadow: 2px 2px 0 0 rgba(45,45,45,0.18) !important;
        }

        div[data-testid="stTextInput"] input:focus,
        div[data-testid="stTextArea"] textarea:focus,
        div[data-testid="stChatInput"] textarea:focus {
            border-color: var(--ds-blue) !important;
            box-shadow: 0 0 0 3px rgba(45,93,161,0.18), 2px 2px 0 0 var(--ds-ink) !important;
            outline: none !important;
        }

        .stAlert {
            border: 2px dashed var(--ds-ink);
            border-radius: var(--ds-wobbly-md);
            box-shadow: var(--ds-shadow-soft);
        }

        .ds-tool {
            display: inline-block;
            border: 2px solid var(--ds-ink);
            border-radius: 12px 255px 14px 225px / 225px 12px 255px 14px;
            background: var(--ds-blue);
            color: var(--ds-white);
            box-shadow: 2px 2px 0 0 var(--ds-ink);
            padding: .12rem .62rem;
            font-size: 1rem;
            font-weight: 700;
            margin-bottom: .45rem;
            transform: rotate(-.6deg);
        }

        .ds-path {
            border: 2px dashed var(--ds-ink);
            background: var(--ds-yellow);
            padding: .65rem .8rem;
            border-radius: var(--ds-wobbly-md);
            color: var(--ds-ink);
            margin-top: .8rem;
            box-shadow: var(--ds-shadow-soft);
        }

        h1, h2, h3 {
            letter-spacing: 0 !important;
            font-family: "Kalam", "Patrick Hand", cursive !important;
        }

        p, li, label, span, textarea, input {
            font-family: "Patrick Hand", "Comic Sans MS", cursive !important;
        }

        code, pre {
            font-family: "Patrick Hand", "Comic Sans MS", cursive !important;
            font-size: 1rem !important;
        }

        @media (max-width: 760px) {
            .block-container {
                padding-left: 1rem;
                padding-right: 1rem;
            }

            .ds-hero {
                transform: rotate(0deg);
                box-shadow: var(--ds-shadow);
            }

            .ds-title {
                font-size: 2.45rem;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_hero(title: str, subtitle: str) -> None:
    safe_title = escape(title)
    safe_subtitle = escape(subtitle)
    st.markdown(
        f"""
        <div class="ds-hero">
            <div class="ds-kicker">DeepStudy Learning Agent</div>
            <h1 class="ds-title">{safe_title}</h1>
            <div class="ds-subtitle">{safe_subtitle}</div>
            <svg width="240" height="42" viewBox="0 0 240 42" fill="none" aria-hidden="true">
                <path d="M7 25C38 4 64 44 100 19C139 -7 162 36 197 18C211 11 224 10 234 14"
                      stroke="#2d2d2d" stroke-width="3" stroke-linecap="round" stroke-dasharray="8 8"/>
            </svg>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_command_tips() -> None:
    st.markdown(
        """
        <div class="ds-section-title">常用指令</div>
        <div class="ds-command-grid">
            <div class="ds-command"><code>/plan 课程名</code><span>结合学习档案生成计划</span></div>
            <div class="ds-command"><code>/profile 课程 ...</code><span>保存考试日期、薄弱点和目标</span></div>
            <div class="ds-command"><code>/checkin 课程 ...</code><span>记录今日复习进度</span></div>
            <div class="ds-command"><code>/mistake 课程 ...</code><span>整理错题和补救建议</span></div>
            <div class="ds-command"><code>/import 课程 路径</code><span>导入 PDF/PPT/Word 课件</span></div>
            <div class="ds-command"><code>/courseqa 课程 问题</code><span>基于课程资料检索问答</span></div>
            <div class="ds-command"><code>/web 搜索词</code><span>联网查询并总结资料</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def ensure_chat_state() -> None:
    if "chat_messages" not in st.session_state:
        st.session_state.chat_messages = []
    if "lc_history" not in st.session_state:
        st.session_state.lc_history = []


def run_deepstudy_input(user_input: str) -> dict:
    result = get_service().chat("streamlit_user", user_input)
    return result


def speaker_badge(role: str) -> str:
    if role == "user":
        return '<span class="ds-speaker ds-speaker-user">ME</span>'
    return '<span class="ds-speaker ds-speaker-ai">AI</span>'


def sidebar() -> str:
    pages = ["智能问答", "学习档案", "进度与错题", "课程资料库", "运行记录"]
    query_page = st.query_params.get("page", "")
    default_index = pages.index(query_page) if query_page in pages else 0
    st.sidebar.markdown(
        """
        <div class="ds-sidebar-brand">
            <div class="ds-sidebar-title">DeepStudy</div>
            <div class="ds-sidebar-note">校园课程学习 Agent</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    page = st.sidebar.radio(
        "功能导航",
        pages,
        index=default_index,
        label_visibility="collapsed",
    )
    st.sidebar.divider()
    st.sidebar.markdown("**Quick Commands**")
    st.sidebar.code(
        """/profile 高等数学 ...
/plan 高等数学
/checkin 高等数学 今天完成了...
/progress 高等数学
/mistake 高数 洛必达法则 用错条件
/import 高等数学 课件路径
/courseqa 高等数学 问题
/web 搜索词或URL""",
        language="text",
    )
    st.sidebar.divider()
    status = get_status()
    st.sidebar.markdown("**API Key**")
    st.sidebar.caption(f"Status: {'configured' if status.configured else 'not configured'}")
    st.sidebar.caption(f"Key: {status.masked_key}")
    st.sidebar.caption(f"Model: {status.model}")
    with st.sidebar.form("api_key_form"):
        api_key = st.text_input("DEEPSEEK_API_KEY", type="password")
        model = st.text_input("DEEPSEEK_MODEL", value=status.model)
        submitted = st.form_submit_button("Save API Key")
    if submitted:
        try:
            new_status = set_api_key(api_key, model)
            reset_service()
            st.sidebar.success(f"Saved: {new_status.masked_key}")
        except Exception as error:
            st.sidebar.error(str(error))
    if st.sidebar.button("Clear API Key"):
        delete_api_key()
        reset_service()
        st.sidebar.warning("API Key cleared")
    st.sidebar.divider()
    st.sidebar.caption("Project")
    st.sidebar.write(str(core.BASE_DIR))
    return page


def page_chat() -> None:
    ensure_chat_state()
    render_hero(
        "DeepStudy 智能问答",
        "在下方输入学习问题，DeepStudy 会帮你解释知识点、生成计划、整理错题、检索资料或联网总结。",
    )
    render_command_tips()
    st.markdown('<div class="ds-section-title">对话区</div>', unsafe_allow_html=True)

    for message in st.session_state.chat_messages:
        with st.chat_message(message["role"]):
            st.markdown(speaker_badge(message["role"]), unsafe_allow_html=True)
            if message.get("tool"):
                st.markdown(f'<span class="ds-tool">当前选择工具：{message["tool"]}</span>', unsafe_allow_html=True)
            st.markdown(message["content"])
            if message.get("saved_path"):
                saved_path = Path(message["saved_path"])
                st.markdown(f'<div class="ds-path">已生成文件：{saved_path}</div>', unsafe_allow_html=True)
                if saved_path.exists():
                    st.download_button(
                        "下载生成文档",
                        data=saved_path.read_bytes(),
                        file_name=saved_path.name,
                        mime="text/markdown",
                        key=f"download_{len(st.session_state.chat_messages)}_{saved_path.name}",
                    )

    user_input = st.chat_input("输入学习问题或 / 指令")
    if user_input:
        st.session_state.chat_messages.append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.markdown(speaker_badge("user"), unsafe_allow_html=True)
            st.markdown(user_input)

        with st.chat_message("assistant"):
            st.markdown(speaker_badge("assistant"), unsafe_allow_html=True)
            with st.spinner("DeepStudy 正在处理..."):
                try:
                    result = run_deepstudy_input(user_input)
                    selected_tools = result["tool"]
                    output = result["reply"]
                    saved_path = result.get("saved_path")
                except Exception as error:
                    selected_tools, output, saved_path = "运行错误", f"运行出错：{error}", None
            st.markdown(f'<span class="ds-tool">当前选择工具：{selected_tools}</span>', unsafe_allow_html=True)
            st.markdown(output)
            if saved_path:
                path = Path(saved_path)
                st.markdown(f'<div class="ds-path">已生成文件：{path}</div>', unsafe_allow_html=True)
                if path.exists():
                    st.download_button(
                        "下载生成文档",
                        data=path.read_bytes(),
                        file_name=path.name,
                        mime="text/markdown",
                    )

        st.session_state.chat_messages.append(
            {"role": "assistant", "tool": selected_tools, "content": output, "saved_path": saved_path}
        )


def page_profile() -> None:
    render_hero(
        "学习档案",
        "把课程、考试日期、薄弱点和目标保存下来，之后生成学习计划时不用反复说明背景。",
    )

    with st.form("profile_form"):
        col1, col2 = st.columns(2)
        course = col1.text_input("课程", value="高等数学")
        exam_date = col2.text_input("考试日期", value="2026-05-13")
        level = col1.text_input("当前水平", value="中等偏弱")
        daily_time = col2.text_input("每日可学", value="2小时")
        weak_points = st.text_input("薄弱点", value="极限,积分应用,级数")
        goal = st.text_input("目标", value="80分")
        submitted = st.form_submit_button("保存学习档案", type="primary")

    if submitted:
        content = (
            f"{course} 考试日期={exam_date} 当前水平={level} "
            f"薄弱点={weak_points} 每日可学={daily_time} 目标={goal}"
        )
        st.success(core.handle_profile(content))

    st.markdown('<div class="ds-section-title">查看已有档案</div>', unsafe_allow_html=True)
    col1, col2 = st.columns([3, 1])
    view_course = col1.text_input("查看课程档案", value="高等数学", label_visibility="collapsed")
    if col2.button("查看档案", use_container_width=True):
        st.info(core.handle_profile(view_course))


def page_progress_mistakes() -> None:
    render_hero(
        "进度与错题",
        "用打卡记录复习状态，用错题本沉淀薄弱点，让 Agent 更像一个持续跟踪的学习助手。",
    )

    tab_progress, tab_mistake = st.tabs(["复习进度", "错题本"])

    with tab_progress:
        with st.form("checkin_form"):
            course = st.text_input("课程", value="高等数学", key="checkin_course")
            detail = st.text_area("今日完成内容", value="今天完成了极限和导数")
            submitted = st.form_submit_button("记录打卡", type="primary")
        if submitted:
            st.success(core.handle_checkin(f"{course} {detail}"))

        progress_course = st.text_input("查看进度课程", value="高等数学")
        if st.button("查看复习进度"):
            st.info(core.handle_progress(progress_course))

    with tab_mistake:
        with st.form("mistake_form"):
            course = st.text_input("课程", value="高数", key="mistake_course")
            description = st.text_area("错题描述", value="洛必达法则 用错条件")
            submitted = st.form_submit_button("记录错题", type="primary")
        if submitted:
            try:
                llm = get_service().llm
                st.success(core.handle_mistake(f"{course} {description}", llm))
            except Exception as error:
                st.error(f"记录失败：{error}")

        mistakes_course = st.text_input("查看错题课程", value="高数")
        if st.button("查看错题本"):
            st.info(core.handle_mistakes(mistakes_course))


def page_materials() -> None:
    render_hero(
        "课程资料库",
        "导入 PDF、PPTX、DOCX、TXT、MD 等课件后，系统会建立本地索引，并在回答中带上引用来源。",
    )

    tab_import, tab_qa = st.tabs(["导入资料", "资料问答"])

    with tab_import:
        with st.form("import_form"):
            course = st.text_input("课程", value="高等数学")
            path = st.text_input("课件文件或文件夹路径", value=r"C:\Users\14695\Desktop\高数课件")
            submitted = st.form_submit_button("导入并建立索引", type="primary")
        if submitted:
            with st.spinner("正在导入课件并建立向量索引..."):
                st.info(core.handle_import(f'{course} "{path}"'))

    with tab_qa:
        with st.form("courseqa_form"):
            course = st.text_input("课程", value="高等数学", key="qa_course")
            question = st.text_area("问题", value="极限的定义是什么？")
            submitted = st.form_submit_button("检索并回答", type="primary")
        if submitted:
            try:
                llm = get_service().llm
                with st.spinner("正在检索课程资料..."):
                    st.markdown(core.handle_courseqa(f"{course} {question}", llm))
            except Exception as error:
                st.error(f"问答失败：{error}")


def page_history() -> None:
    render_hero(
        "运行记录",
        "这里展示系统持久化文件，便于课程答辩时说明 Agent 的记忆、状态和资料检索能力。",
    )

    col1, col2 = st.columns(2)
    with col1:
        st.markdown('<div class="ds-card"><div class="ds-card-title">对话记录</div><div class="ds-card-value">chat_history.txt</div></div>', unsafe_allow_html=True)
        st.write(f"`{core.CHAT_HISTORY_FILE}`")
        st.markdown('<div class="ds-card"><div class="ds-card-title">学习档案</div><div class="ds-card-value">profiles.json</div></div>', unsafe_allow_html=True)
        st.write(f"`{core.PROFILES_FILE}`")
    with col2:
        st.markdown('<div class="ds-card"><div class="ds-card-title">复习进度 / 错题</div><div class="ds-card-value">JSON State</div></div>', unsafe_allow_html=True)
        st.write(f"`{core.PROGRESS_FILE}`")
        st.write(f"`{core.MISTAKES_FILE}`")
        st.markdown('<div class="ds-card"><div class="ds-card-title">向量索引</div><div class="ds-card-value">vector_index.json</div></div>', unsafe_allow_html=True)
        st.write(f"`{core.VECTOR_INDEX_FILE}`")

    if core.CHAT_HISTORY_FILE.exists():
        st.text_area(
            "最近对话记录",
            core.CHAT_HISTORY_FILE.read_text(encoding="utf-8")[-5000:],
            height=360,
        )
    else:
        st.info("暂无对话记录。")


def main() -> None:
    apply_theme()
    page = sidebar()
    if page == "智能问答":
        page_chat()
    elif page == "学习档案":
        page_profile()
    elif page == "进度与错题":
        page_progress_mistakes()
    elif page == "课程资料库":
        page_materials()
    else:
        page_history()


if __name__ == "__main__":
    main()

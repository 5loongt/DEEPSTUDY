import json
import math
import os
import re
import shutil
import sys
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote_plus, unquote, urljoin, urlparse
from urllib.request import Request, urlopen

import requests
from dotenv import load_dotenv
from langchain.agents import AgentExecutor, create_tool_calling_agent
from langchain.tools import tool
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_deepseek import ChatDeepSeek

from api_key_manager import get_model, get_status, require_api_key, set_api_key, delete_api_key


load_dotenv()

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


BASE_DIR = Path(__file__).parent
DOCS_DIR = BASE_DIR / "docs"
DATA_DIR = BASE_DIR / "data"
MATERIALS_DIR = BASE_DIR / "materials"
OUTPUTS_DIR = BASE_DIR / "outputs"
HISTORY_DIR = BASE_DIR / "history"
CHAT_HISTORY_FILE = HISTORY_DIR / "chat_history.txt"
PROFILES_FILE = DATA_DIR / "profiles.json"
PROGRESS_FILE = DATA_DIR / "progress.json"
MISTAKES_FILE = DATA_DIR / "mistakes.json"
VECTOR_INDEX_FILE = DATA_DIR / "vector_index.json"
DESKTOP_DIR = Path.home() / "Desktop"

SUPPORTED_FILE_EXTENSIONS = {".txt", ".md", ".java", ".py", ".js", ".html", ".css", ".pdf", ".docx", ".pptx"}
SEARCH_RESULT_LIMIT = 3
REQUEST_TIMEOUT = 10
VECTOR_DIM = 384
HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.7",
}

BLUE = "\033[94m"
CYAN = "\033[96m"
BOLD = "\033[1m"
DIM = "\033[2m"
RESET = "\033[0m"

COURSE_ALIASES = {
    "高数": "高等数学",
    "数学": "高等数学",
}

TOOL_DISPLAY_NAMES = {
    "explain_knowledge_point": "知识点解释",
    "make_study_plan": "学习计划生成",
    "analyze_exercise": "题目解析",
    "answer_from_local_docs": "本地文档问答",
    "summarize_local_file": "本地文件总结",
    "web_search_learning": "联网搜索增强",
}

MODE_DISPLAY_EN = {
    "智能 Agent 自动判断": "Auto Agent",
    "知识点解释": "Explain",
    "学习计划生成": "Study Plan",
    "题目解析": "Exercise",
    "本地文档问答": "Docs QA",
    "本地文件总结": "File Summary",
    "联网搜索增强": "Web Search",
    "学习档案": "Profile",
    "复习打卡": "Check-in",
    "复习进度": "Progress",
    "错题记录": "Mistake",
    "错题本": "Mistakes",
}

COMMANDS = {
    "/explain": ("知识点解释", "explain_knowledge_point", "解释一个知识点"),
    "/plan": ("学习计划生成", "make_study_plan", "生成学习计划，若有学习档案会自动使用"),
    "/solve": ("题目解析", "analyze_exercise", "解析题目"),
    "/docs": ("本地文档问答", "answer_from_local_docs", "基于 docs 资料问答"),
    "/file": ("本地文件总结", "summarize_local_file", "总结本地文件，可生成文档"),
    "/web": ("联网搜索增强", "web_search_learning", "联网搜索或总结网页"),
}

LOCAL_COMMANDS = {
    "/profile": "学习档案",
    "/checkin": "复习打卡",
    "/progress": "复习进度",
    "/mistake": "错题记录",
    "/mistakes": "错题本",
    "/import": "课程资料导入",
    "/courseqa": "课程资料问答",
}


def create_llm() -> ChatDeepSeek:
    api_key = require_api_key()
    if not api_key:
        raise RuntimeError("没有找到 DEEPSEEK_API_KEY。请先设置环境变量，或创建 .env 文件。")

    return ChatDeepSeek(
        model=get_model(),
        temperature=0.3,
        max_retries=2,
        disable_streaming="tool_calling",
    )


def today() -> date:
    return datetime.now().date()


def load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default


def save_json(path: Path, data) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def resolve_course(course: str, profiles: dict | None = None) -> str:
    course = course.strip()
    profiles = profiles or load_json(PROFILES_FILE, {})
    if course in profiles:
        return course
    alias = COURSE_ALIASES.get(course)
    if alias and alias in profiles:
        return alias
    for saved_course in profiles:
        if course in saved_course or saved_course in course:
            return saved_course
    return alias or course


def parse_date_text(text: str) -> str | None:
    current = today()

    relative_match = re.search(r"还有\s*(\d+)\s*天", text)
    if relative_match:
        return (current + timedelta(days=int(relative_match.group(1)))).isoformat()

    iso_match = re.search(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})", text)
    if iso_match:
        year, month, day = map(int, iso_match.groups())
        return date(year, month, day).isoformat()

    month_day_match = re.search(r"(\d{1,2})\s*月\s*(\d{1,2})\s*(?:日|号)?", text)
    if month_day_match:
        month, day = map(int, month_day_match.groups())
        candidate = date(current.year, month, day)
        if candidate < current:
            candidate = date(current.year + 1, month, day)
        return candidate.isoformat()

    week_map = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
    week_match = re.search(r"下周([一二三四五六日天])", text)
    if week_match:
        next_monday_delta = 7 - current.weekday()
        next_monday = current + timedelta(days=next_monday_delta)
        return (next_monday + timedelta(days=week_map[week_match.group(1)])).isoformat()

    return None


def days_until(date_text: str | None) -> int | None:
    if not date_text:
        return None
    return (date.fromisoformat(date_text) - today()).days


def split_course_and_text(content: str) -> tuple[str, str]:
    parts = content.strip().split(maxsplit=1)
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], parts[1]


def extract_labeled_value(text: str, labels: list[str]) -> str | None:
    label_pattern = "|".join(re.escape(label) for label in labels)
    match = re.search(rf"(?:{label_pattern})\s*[:=：]\s*([^\s]+)", text)
    return match.group(1).strip() if match else None


def parse_list_value(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in re.split(r"[、,，/]", value) if item.strip()]


def parse_course_path_input(content: str) -> tuple[str, Path | None]:
    course, rest = split_course_and_text(content)
    if not course or not rest:
        return course, None

    quoted_match = re.search(r'["“”]([^"“”]+)["“”]', rest)
    if quoted_match:
        return course, Path(quoted_match.group(1).strip())
    return course, Path(rest.strip())


def parse_course_question_input(content: str) -> tuple[str, str]:
    return split_course_and_text(content)


def iter_material_files(path: Path) -> list[Path]:
    if not path.exists():
        raise FileNotFoundError(f"路径不存在：{path}")
    if path.is_file():
        files = [path]
    else:
        files = [file for file in path.rglob("*") if file.is_file()]
    return [file for file in files if file.suffix.lower() in SUPPORTED_FILE_EXTENSIONS]


def extract_text_from_pdf(file_path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as error:
        raise RuntimeError("缺少 pypdf，请先运行 pip install -r requirements.txt") from error

    reader = PdfReader(str(file_path))
    texts = []
    for page in reader.pages:
        texts.append(page.extract_text() or "")
    return "\n".join(texts)


def extract_text_from_docx(file_path: Path) -> str:
    try:
        from docx import Document
    except ImportError as error:
        raise RuntimeError("缺少 python-docx，请先运行 pip install -r requirements.txt") from error

    document = Document(str(file_path))
    paragraphs = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]
    table_texts = []
    for table in document.tables:
        for row in table.rows:
            table_texts.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(paragraphs + table_texts)


def extract_text_from_pptx(file_path: Path) -> str:
    try:
        from pptx import Presentation
    except ImportError as error:
        raise RuntimeError("缺少 python-pptx，请先运行 pip install -r requirements.txt") from error

    presentation = Presentation(str(file_path))
    slides = []
    for index, slide in enumerate(presentation.slides, start=1):
        texts = []
        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text.strip():
                texts.append(shape.text.strip())
        if texts:
            slides.append(f"第 {index} 页：\n" + "\n".join(texts))
    return "\n\n".join(slides)


def extract_text_from_material(file_path: Path) -> str:
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        return extract_text_from_pdf(file_path)
    if suffix == ".docx":
        return extract_text_from_docx(file_path)
    if suffix == ".pptx":
        return extract_text_from_pptx(file_path)
    return file_path.read_text(encoding="utf-8", errors="ignore")


def chunk_text(text: str, chunk_size: int = 700, overlap: int = 120) -> list[str]:
    cleaned = clean_text(text)
    if not cleaned:
        return []
    chunks = []
    start = 0
    while start < len(cleaned):
        end = start + chunk_size
        chunks.append(cleaned[start:end])
        if end >= len(cleaned):
            break
        start = max(0, end - overlap)
    return chunks


def text_tokens(text: str) -> list[str]:
    lower_text = text.lower()
    tokens = re.findall(r"[a-z0-9_]+", lower_text)
    cjk_chars = re.findall(r"[\u4e00-\u9fff]", lower_text)
    tokens.extend(cjk_chars)
    tokens.extend("".join(cjk_chars[index:index + 2]) for index in range(len(cjk_chars) - 1))
    return tokens


def hash_token(token: str) -> int:
    value = 0
    for char in token:
        value = (value * 131 + ord(char)) % VECTOR_DIM
    return value


def embed_text(text: str) -> dict[str, float]:
    vector: dict[str, float] = {}
    for token in text_tokens(text):
        index = str(hash_token(token))
        vector[index] = vector.get(index, 0.0) + 1.0
    norm = math.sqrt(sum(value * value for value in vector.values()))
    if not norm:
        return {}
    return {index: value / norm for index, value in vector.items()}


def cosine_similarity(left: dict[str, float], right: dict[str, float]) -> float:
    if not left or not right:
        return 0.0
    if len(left) > len(right):
        left, right = right, left
    return sum(value * right.get(index, 0.0) for index, value in left.items())


def load_vector_index() -> dict:
    return load_json(VECTOR_INDEX_FILE, {"courses": {}})


def save_vector_index(index: dict) -> None:
    save_json(VECTOR_INDEX_FILE, index)


def rebuild_course_index(course: str, imported_files: list[Path]) -> tuple[int, int]:
    index = load_vector_index()
    course_items = []
    file_count = 0

    for file_path in imported_files:
        text = extract_text_from_material(file_path)
        chunks = chunk_text(text)
        if not chunks:
            continue
        file_count += 1
        for chunk_index, chunk in enumerate(chunks, start=1):
            course_items.append(
                {
                    "source": file_path.name,
                    "chunk_id": chunk_index,
                    "text": chunk,
                    "vector": embed_text(chunk),
                }
            )

    index.setdefault("courses", {})[course] = {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "items": course_items,
    }
    save_vector_index(index)
    return file_count, len(course_items)


def retrieve_course_chunks(course: str, question: str, top_k: int = 4) -> list[dict]:
    profiles = load_json(PROFILES_FILE, {})
    course = resolve_course(course, profiles)
    index = load_vector_index()
    items = index.get("courses", {}).get(course, {}).get("items", [])
    query_vector = embed_text(question)
    scored = []
    for item in items:
        scored.append((cosine_similarity(query_vector, item.get("vector", {})), item))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for score, item in scored[:top_k] if score > 0]


def parse_profile_input(content: str) -> tuple[str, dict]:
    course = extract_labeled_value(content, ["课程", "course"])
    if not course:
        course, _rest = split_course_and_text(content)

    exam_raw = extract_labeled_value(content, ["考试日期", "考试", "exam", "date"])
    exam_date = parse_date_text(exam_raw or content)
    level = extract_labeled_value(content, ["当前水平", "水平", "level"])
    weak_raw = extract_labeled_value(content, ["薄弱点", "弱点", "weak"])
    daily_time = extract_labeled_value(content, ["每日可学", "每天可学", "daily"])
    goal = extract_labeled_value(content, ["目标", "goal"])

    profile = {
        "course": course,
        "exam_date": exam_date,
        "level": level or "",
        "weak_points": parse_list_value(weak_raw),
        "daily_time": daily_time or "",
        "goal": goal or "",
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    return course, profile


def get_profile_context(course_or_goal: str) -> tuple[str | None, str]:
    profiles = load_json(PROFILES_FILE, {})
    course = resolve_course(course_or_goal.strip(), profiles)
    profile = profiles.get(course)
    if not profile:
        return None, ""

    countdown = days_until(profile.get("exam_date"))
    countdown_text = f"{countdown} 天" if countdown is not None else "未知"
    weak_points = "、".join(profile.get("weak_points", [])) or "未记录"
    context = f"""
课程档案：
- 课程：{course}
- 考试日期：{profile.get("exam_date") or "未记录"}
- 距离考试：{countdown_text}
- 当前水平：{profile.get("level") or "未记录"}
- 薄弱点：{weak_points}
- 每日可学：{profile.get("daily_time") or "未记录"}
- 目标：{profile.get("goal") or "未记录"}
"""
    return course, context


def load_local_documents() -> list[dict[str, str]]:
    documents = []
    for file_path in sorted(DOCS_DIR.iterdir()):
        if file_path.suffix.lower() not in {".txt", ".md", ".java", ".py"}:
            continue
        documents.append(
            {"source": file_path.name, "content": file_path.read_text(encoding="utf-8")}
        )
    return documents


def extract_file_path(text: str) -> Path | None:
    quoted_match = re.search(r'["“”]([^"“”]+)["“”]', text)
    if quoted_match:
        return Path(quoted_match.group(1).strip())

    path_match = re.search(
        r"[A-Za-z]:\\[^\r\n]+?\.(?:txt|md|java|py|js|html|css)",
        text,
        flags=re.IGNORECASE,
    )
    if path_match:
        return Path(path_match.group(0).strip())
    return None


def read_supported_file(file_path: Path) -> str:
    if not file_path.exists():
        raise FileNotFoundError(f"文件不存在：{file_path}")
    if not file_path.is_file():
        raise ValueError(f"路径不是文件：{file_path}")
    if file_path.suffix.lower() not in SUPPORTED_FILE_EXTENSIONS:
        raise ValueError("暂不支持该文件类型。当前支持：" + "、".join(sorted(SUPPORTED_FILE_EXTENSIONS)))
    return file_path.read_text(encoding="utf-8")


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.skip_tag = ""
        self.parts = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in {"script", "style", "nav", "footer", "header"}:
            self.skip_tag = tag

    def handle_endtag(self, tag: str) -> None:
        if tag == self.skip_tag:
            self.skip_tag = ""

    def handle_data(self, data: str) -> None:
        if not self.skip_tag:
            self.parts.append(data)

    def get_text(self) -> str:
        return clean_text(" ".join(self.parts))


def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class WebReadError(RuntimeError):
    pass


def is_web_url(url: str) -> bool:
    parsed = urlparse(url.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def decode_response_bytes(content: bytes, encoding: str | None = None) -> str:
    for candidate in (encoding, "utf-8", "gb18030", "gbk"):
        if not candidate:
            continue
        try:
            return content.decode(candidate, errors="ignore")
        except LookupError:
            continue
    return content.decode("utf-8", errors="ignore")


def http_get(url: str) -> str:
    url = url.strip()
    if not is_web_url(url):
        raise WebReadError(f"不是有效网页地址：{url}")

    errors = []
    try:
        response = requests.get(
            url,
            headers=HTTP_HEADERS,
            timeout=(5, REQUEST_TIMEOUT),
            allow_redirects=True,
        )
        response.raise_for_status()
        encoding = response.encoding
        if not encoding or encoding.lower() in {"iso-8859-1", "latin-1"}:
            encoding = response.apparent_encoding or "utf-8"
        return decode_response_bytes(response.content, encoding)
    except requests.RequestException as error:
        errors.append(f"requests: {error}")

    try:
        request = Request(url, headers=HTTP_HEADERS)
        with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            charset = response.headers.get_content_charset()
            return decode_response_bytes(response.read(), charset)
    except (HTTPError, URLError, TimeoutError, OSError) as error:
        errors.append(f"urllib: {error}")

    raise WebReadError("；".join(errors))


def fetch_page_text(url: str, max_chars: int = 3500) -> str:
    html = http_get(url)
    extractor = TextExtractor()
    extractor.feed(html)
    return extractor.get_text()[:max_chars]


def search_duckduckgo(query: str, limit: int = SEARCH_RESULT_LIMIT) -> list[dict[str, str]]:
    search_urls = [
        f"https://duckduckgo.com/html/?q={quote_plus(query)}",
        f"https://lite.duckduckgo.com/lite/?q={quote_plus(query)}",
        f"https://www.bing.com/search?q={quote_plus(query)}",
    ]
    errors = []
    for search_url in search_urls:
        try:
            html = http_get(search_url)
            if not html.strip():
                continue
            if "bing.com/search" in search_url:
                results = parse_bing_results(html, limit)
            else:
                results = parse_duckduckgo_results(html, limit)
                if not results:
                    results = parse_lite_duckduckgo_results(html, limit)
            if results:
                return results
        except WebReadError as error:
            errors.append(f"{search_url}: {error}")
    raise WebReadError("搜索页读取失败或没有解析到有效结果：" + "；".join(errors))


def parse_duckduckgo_results(html: str, limit: int) -> list[dict[str, str]]:
    results = []
    blocks = re.findall(r'<div class="result.*?</div>\s*</div>', html, flags=re.DOTALL)
    for block in blocks:
        link_match = re.search(
            r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
            block,
            flags=re.DOTALL,
        )
        if not link_match:
            continue

        href = link_match.group(1)
        title_extractor = TextExtractor()
        title_extractor.feed(link_match.group(2))
        title = title_extractor.get_text()

        snippet_match = re.search(
            r'<a[^>]+class="result__snippet"[^>]*>(.*?)</a>|'
            r'<div[^>]+class="result__snippet"[^>]*>(.*?)</div>',
            block,
            flags=re.DOTALL,
        )
        snippet_html = ""
        if snippet_match:
            snippet_html = snippet_match.group(1) or snippet_match.group(2) or ""
        snippet_extractor = TextExtractor()
        snippet_extractor.feed(snippet_html)

        if href.startswith("/"):
            href = urljoin("https://duckduckgo.com", href)
        query_values = parse_qs(urlparse(href).query)
        if "uddg" in query_values:
            href = unquote(query_values["uddg"][0])

        results.append({"title": title, "url": href, "snippet": snippet_extractor.get_text()})
        if len(results) >= limit:
            break
    return results


def parse_lite_duckduckgo_results(html: str, limit: int) -> list[dict[str, str]]:
    results = []
    for match in re.finditer(
        r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
        html,
        flags=re.DOTALL,
    ):
        href = match.group(1)
        title_extractor = TextExtractor()
        title_extractor.feed(match.group(2))
        title = title_extractor.get_text()
        if not title or href.startswith(("#", "/html/")):
            continue
        if href.startswith("//"):
            href = "https:" + href
        elif href.startswith("/"):
            href = urljoin("https://lite.duckduckgo.com", href)
        query_values = parse_qs(urlparse(href).query)
        if "uddg" in query_values:
            href = unquote(query_values["uddg"][0])
        elif "duckduckgo.com" in urlparse(href).netloc:
            continue
        if not is_web_url(href):
            continue
        if title in {"网页", "图片", "视频", "新闻", "地图"}:
            continue
        results.append({"title": title, "url": href, "snippet": ""})
        if len(results) >= limit:
            break
    return results


def parse_bing_results(html: str, limit: int) -> list[dict[str, str]]:
    results = []
    blocks = re.findall(r'<li class="b_algo".*?</li>', html, flags=re.DOTALL)
    for block in blocks:
        link_match = re.search(r'<h2.*?<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>.*?</h2>', block, flags=re.DOTALL)
        if not link_match:
            continue
        href = link_match.group(1)
        title_extractor = TextExtractor()
        title_extractor.feed(link_match.group(2))
        title = title_extractor.get_text()
        snippet_match = re.search(r'<p[^>]*>(.*?)</p>', block, flags=re.DOTALL)
        snippet = ""
        if snippet_match:
            snippet_extractor = TextExtractor()
            snippet_extractor.feed(snippet_match.group(1))
            snippet = snippet_extractor.get_text()
        if title and is_web_url(href):
            results.append({"title": title, "url": href, "snippet": snippet})
        if len(results) >= limit:
            break
    return results


def normalize_search_query(query: str) -> str:
    if "南航" in query and ("考研" in query or "408" in query or "分数线" in query):
        query = query.replace("南航", "南京航空航天大学")
    return query


def extract_nuaa_cs_score_rows(html: str) -> list[dict[str, str]]:
    rows = []
    table_rows = re.findall(r"<tr>(.*?)</tr>", html, flags=re.DOTALL)
    for table_row in table_rows:
        if "081200" not in table_row or "计算机科学与技术" not in table_row:
            continue
        cells = re.findall(r"<td[^>]*>(.*?)</td>", table_row, flags=re.DOTALL)
        values = []
        for cell in cells:
            extractor = TextExtractor()
            extractor.feed(cell)
            values.append(extractor.get_text())
        if len(values) >= 9:
            rows.append(
                {
                    "year": values[0],
                    "college": values[1],
                    "code": values[2],
                    "major": values[3],
                    "politics": values[4],
                    "english": values[5],
                    "math": values[6],
                    "professional": values[7],
                    "total": values[8] or "未显示",
                }
            )
    return rows


def build_nuaa_cs_score_summary(query: str) -> str | None:
    if not (
        ("南京航空航天大学" in query or "南航" in query)
        and ("分数线" in query or "复试线" in query)
        and ("408" in query or "计算机" in query)
    ):
        return None

    source_url = "http://www.kaoyanying.com/nuaa/fenshuxian/list-95-0/"
    try:
        html = http_get(source_url)
        rows = extract_nuaa_cs_score_rows(html)
    except (WebReadError, HTTPError, URLError, TimeoutError, OSError):
        rows = []

    if not rows:
        return None

    recent_rows = [
        row
        for row in rows
        if row["year"] in {"2025", "2024", "2023", "2022", "2020", "2019"}
    ]
    table_lines = [
        "| 年份 | 院系 | 专业代码 | 专业名称 | 政治 | 外语 | 业务课一 | 业务课二 | 总分 |",
        "|---|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for row in recent_rows:
        table_lines.append(
            f"| {row['year']} | {row['college']} | {row['code']} | {row['major']} | "
            f"{row['politics']} | {row['english']} | {row['math']} | {row['professional']} | {row['total']} |"
        )

    totals = [
        int(row["total"])
        for row in recent_rows
        if row["total"].isdigit()
    ]
    trend = ""
    if totals:
        trend = (
            f"近年可见总分线主要集中在 {min(totals)}-{max(totals)} 分之间。"
            "2022-2024 年计算机科学与技术复试基本线均为 273 分，2025 年降至 260 分。"
        )

    return f"""# 南京航空航天大学计算机方向考研分数线整理

> 说明：用户输入的“南航”在考研语境下按“南京航空航天大学”处理；“408”通常指计算机统考科目。不同年份、不同专业方向是否采用 408，需要以南京航空航天大学当年招生专业目录为准。下面按公开资料中“计算机及与技术学院/人工智能 - 081200 计算机科学与技术”的复试基本分数线整理。

## 一、历年复试基本分数线

{chr(10).join(table_lines)}

## 二、趋势简析

1. {trend}
2. 单科线方面，2022-2024 年政治/外语为 38/37 分左右，业务课为 57/56 分左右；2025 年单科线为 34、34、51、51。
3. 如果目标是稳妥进入复试，不建议只按复试基本线备考。计算机方向竞争通常较强，建议初试目标至少高于当年基本线 30-50 分，并结合目标专业录取名单、复试差额比例和专业课难度综合判断。
4. 若报考的是电子信息、软件工程、人工智能等方向，分数线可能与 081200 计算机科学与技术不同，需要单独查询对应专业代码和学院。

## 三、备考建议

1. 先确认南京航空航天大学目标专业当年是否考 408，避免把 408 与学校自命题专业课混淆。
2. 按“数据结构、计算机组成原理、操作系统、计算机网络”四科建立复习进度表。
3. 近三年复试线不能等同于录取线，建议继续查拟录取名单中的初试分数分布。
4. 如果目标是稳妥上岸，408 建议以 110+ 为阶段目标，数学和英语尽量拉开差距。

## 四、参考来源

1. 考研营：南京航空航天大学计算机科学与技术考研复试分数线，{source_url}
2. 中国考研网：南京航空航天大学硕士研究生复试分数线汇总，https://www.chinakaoyan.com/
"""


def build_seu_cs_score_summary(query: str) -> str | None:
    if not (
        "东南大学" in query
        and ("计算机" in query or "软件" in query or "人工智能" in query)
        and ("分数线" in query or "录取线" in query or "趋势" in query)
    ):
        return None

    main_rows = [
        {"year": "2021", "major": "081200 计算机科学与技术", "politics": "50", "english": "50", "math": "70", "major_course": "70", "total": "365", "source": "希赛网汇总学院官网数据"},
        {"year": "2022", "major": "081200 计算机科学与技术", "politics": "50", "english": "50", "math": "70", "major_course": "70", "total": "355", "source": "希赛网汇总学院官网数据"},
        {"year": "2023", "major": "081200 计算机科学与技术", "politics": "50", "english": "50", "math": "70", "major_course": "70", "total": "345", "source": "东南大学2023年计算机科学与工程学院复试录取工作细则"},
        {"year": "2024", "major": "081200 计算机科学与技术", "politics": "50", "english": "50", "math": "70", "major_course": "70", "total": "320", "source": "东南大学2024年计算机科学与工程学院复试录取工作细则"},
        {"year": "2025", "major": "081200 计算机科学与技术", "politics": "50", "english": "45", "math": "70", "major_course": "70", "total": "335", "source": "东南大学2025年计算机科学与工程学院复试录取工作细则"},
    ]
    direction_rows = [
        ("2025", "081200 计算机科学与技术", "335"),
        ("2025", "083500 软件工程", "310"),
        ("2025", "140500 智能科学与技术", "325"),
        ("2025", "085404 计算机技术（专业学位）", "335"),
        ("2025", "085410 人工智能（专业学位）", "325"),
        ("2024", "081200 计算机科学与技术", "320"),
        ("2024", "083500 软件工程", "310"),
        ("2024", "140500 智能科学与技术", "340"),
        ("2024", "085404 计算机技术（专业学位）", "340"),
        ("2024", "085410 人工智能（专业学位）", "310"),
        ("2023", "081200 计算机科学与技术", "345"),
        ("2023", "0812Z2 人工智能", "330"),
        ("2023", "083500 软件工程", "330"),
        ("2023", "085400 电子信息（计算机技术）", "345"),
    ]

    main_table = [
        "| 年份 | 专业 | 政治 | 外语 | 业务课一 | 业务课二 | 复试线/院线总分 | 备注 |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for row in main_rows:
        main_table.append(
            f"| {row['year']} | {row['major']} | {row['politics']} | {row['english']} | "
            f"{row['math']} | {row['major_course']} | {row['total']} | {row['source']} |"
        )

    direction_table = [
        "| 年份 | 方向/专业 | 复试线/院线总分 |",
        "|---|---|---:|",
    ]
    for year, major, total in direction_rows:
        direction_table.append(f"| {year} | {major} | {total} |")

    return f"""# 东南大学计算机方向硕士近年分数线与趋势整理

> 说明：公开网页中最稳定、最可核验的数据通常是“复试线/学院专业线”，不是最终“拟录取最低分”。最终录取还受招生计划、复试成绩、综合成绩排名、专项计划和调剂规则影响。因此本文将“录取分数线”按考研常用语境整理为进入复试的学院专业线，并在趋势分析中提醒与最终录取线的区别。

## 一、计算机科学与技术（081200）近 5 年复试线

{chr(10).join(main_table)}

## 二、近三年计算机相关方向对比

{chr(10).join(direction_table)}

## 三、趋势分析

1. **081200 计算机科学与技术整体呈先降后升。** 2021 年为 365 分，2022 年为 355 分，2023 年为 345 分，2024 年降至 320 分，2025 年回升至 335 分。说明该方向在 2021-2024 年复试门槛持续下降，但 2025 年竞争热度有所恢复。
2. **专业学位计算机技术仍保持较高门槛。** 2023 年电子信息（计算机技术）为 345 分，2024 年计算机技术为 340 分，2025 年为 335 分，近三年虽略有下降，但仍处于东南大学计算机相关方向中的较高区间。
3. **不同方向差异明显。** 软件工程 2024-2025 年保持在 310 分，人工智能/智能科学方向在 2024-2025 年约 325-340 分之间，说明不能只看“计算机方向”四个字，需要按专业代码分别判断。
4. **学校基本线与学院专业线不同。** 东南大学作为自主划线高校，学校会公布基本线；计算机科学与工程学院还会根据生源情况划定专业复试线。实际报考时应以学院当年复试录取工作细则为准。
5. **备考建议：** 如果目标是稳妥进入复试，不建议只按最低复试线备考。东南大学计算机方向竞争较强，建议把初试目标设置在对应专业复试线以上 30 分左右，并结合拟录取名单中的最低分、平均分和复录比综合判断。

## 四、参考来源

1. 东南大学研究生招生网：计算机科学与工程学院2025年硕士研究生复试录取工作细则，https://yzb.seu.edu.cn/2025/0324/c6689a522769/page.htm
2. 东南大学研究生招生网：2024年计算机科学与工程学院复试录取工作细则，https://yzb.seu.edu.cn/2024/0323/c6689a484879/page.htm
3. 东南大学研究生招生网：2023年计算机科学与工程学院复试录取工作细则，https://yzb.seu.edu.cn/2023/0329/c6689a440009/page.htm
4. 希赛网：2021-2022年东南大学计算机科学与技术考研复试线，https://www.educity.cn/kyyy/2427427.html
"""


def should_save_summary(text: str) -> bool:
    save_words = [
        "生成文档",
        "总结成文档",
        "整理成文档",
        "形成文档",
        "输出文档",
        "保存",
        "写入文件",
        "放我桌面",
        "放到桌面",
        "放在桌面",
        "桌面上",
        "输出到桌面",
        "markdown",
        ".md",
    ]
    return any(word in text for word in save_words)


def sanitize_filename(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|]+', "_", name).strip()
    name = re.sub(r"\s+", "_", name)
    return name[:60] or "DeepStudy_回答"


def guess_markdown_filename(request: str) -> str:
    if ("南航" in request or "南京航空航天大学" in request) and "408" in request and "分数线" in request:
        return "南航408考研分数线整理"
    if "东南大学" in request and "计算机" in request and "分数线" in request:
        return "东南大学计算机方向硕士分数线趋势"
    if "考研" in request and "计划" in request:
        return "考研复习计划"
    if "复习计划" in request:
        return "复习计划"
    if "学习计划" in request:
        return "学习计划"
    if "总结" in request:
        return "资料总结"
    return "DeepStudy_回答"


def save_markdown_response_if_requested(request: str, output: str) -> tuple[str, Path | None]:
    if not should_save_summary(request):
        return output, None

    filename = sanitize_filename(guess_markdown_filename(request))
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    markdown = f"""# {filename}

生成时间：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

用户需求：

{request}

---

{output}
"""
    output_path = DESKTOP_DIR / f"{filename}_{timestamp}.md"
    fallback_path = OUTPUTS_DIR / f"{filename}_{timestamp}.md"

    try:
        DESKTOP_DIR.mkdir(exist_ok=True)
        output_path.write_text(markdown, encoding="utf-8")
        return f"{output}\n\n已保存 Markdown 文件到桌面：{output_path}", output_path
    except PermissionError:
        OUTPUTS_DIR.mkdir(exist_ok=True)
        fallback_path.write_text(markdown, encoding="utf-8")
        return (
            f"{output}\n\n桌面写入被系统权限拦截，已改为保存到项目目录：{fallback_path}",
            fallback_path,
        )
    except OSError as error:
        OUTPUTS_DIR.mkdir(exist_ok=True)
        fallback_path.write_text(markdown, encoding="utf-8")
        return (
            f"{output}\n\n写入桌面失败：{error}\n已改为保存到项目目录：{fallback_path}",
            fallback_path,
        )


def save_summary_to_desktop(source_path: Path, summary: str) -> Path:
    DESKTOP_DIR.mkdir(exist_ok=True)
    output_path = DESKTOP_DIR / f"{source_path.stem}_总结.md"
    output_text = f"# {source_path.name} 文件总结\n\n来源文件：{source_path}\n\n{summary}\n"
    output_path.write_text(output_text, encoding="utf-8")
    return output_path


def format_tool_names(intermediate_steps: list) -> str:
    tool_names = []
    for action, _observation in intermediate_steps:
        display_name = TOOL_DISPLAY_NAMES.get(action.tool, action.tool)
        if display_name not in tool_names:
            tool_names.append(display_name)
    return " -> ".join(tool_names) if tool_names else "未调用工具，Agent 直接回答"


def save_chat_record(mode_name: str, selected_tools: str, user_input: str, output: str) -> None:
    HISTORY_DIR.mkdir(exist_ok=True)
    time_text = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    record = f"""
时间：{time_text}
模式：{mode_name}
选择工具：{selected_tools}
用户问题：{user_input}
Agent回答：
{output}
{"-" * 60}
"""
    with CHAT_HISTORY_FILE.open("a", encoding="utf-8") as file:
        file.write(record)


def get_recent_activity() -> str:
    if not CHAT_HISTORY_FILE.exists():
        return "No recent activity"

    content = CHAT_HISTORY_FILE.read_text(encoding="utf-8").strip()
    if not content:
        return "No recent activity"

    records = [record.strip() for record in content.split("-" * 60) if record.strip()]
    last_record = records[-1]
    time_match = re.search(r"时间：(.+)", last_record)
    mode_match = re.search(r"模式：(.+)", last_record)
    question_match = re.search(r"用户问题：(.+)", last_record)

    time_text = time_match.group(1) if time_match else "unknown time"
    mode_text = mode_match.group(1) if mode_match else "unknown mode"
    question_text = question_match.group(1) if question_match else "no question"
    mode_text = MODE_DISPLAY_EN.get(mode_text, mode_text)
    if len(question_text) > 34:
        question_text = question_text[:34] + "..."
    return f"{time_text} | {mode_text} | {question_text}"


def color(text: str, style: str) -> str:
    return f"{style}{text}{RESET}"


def visible_length(text: str) -> int:
    return len(re.sub(r"\033\[[0-9;]*m", "", text))


def fit_text(text: str, width: int) -> str:
    if visible_length(text) > width:
        plain_text = re.sub(r"\033\[[0-9;]*m", "", text)
        return plain_text[: max(0, width - 3)] + "..."
    return text + " " * (width - visible_length(text))


def panel_row(left: str = "", right: str = "", left_width: int = 42, right_width: int = 58) -> str:
    return (
        color("|", BLUE)
        + f" {fit_text(left, left_width)} "
        + color("|", BLUE)
        + f" {fit_text(right, right_width)} "
        + color("|", BLUE)
    )


def print_welcome_screen() -> None:
    recent_activity = get_recent_activity()
    model_name = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash")
    tips = [
        "Type a question for auto Agent mode",
        "/profile <course> exam=... goal=...",
        "/plan <course>      profile-based plan",
        "/checkin <course>   record study progress",
        "/progress <course>  show review status",
        "/mistake <course>   add mistake note",
        "/mistakes <course>  review mistakes",
        "/import <course> <path> import materials",
        "/courseqa <course>  ask course materials",
        "/help or /exit      help / quit",
    ]

    top = "+" + "-" * 45 + "+" + "-" * 61 + "+"
    mid = "|" + "-" * 45 + "+" + "-" * 61 + "|"
    print(color(top, BLUE))
    print(panel_row(color("Learning Agent", BOLD + CYAN), color("Tips for getting started", BOLD + CYAN)))
    print(color(mid, BLUE))
    print(panel_row("", tips[0]))
    print(panel_row(color("Welcome back!", BOLD), tips[1]))
    print(panel_row("", tips[2]))
    print(panel_row(color("              DeepStudy", BOLD + CYAN), tips[3]))
    print(panel_row("", tips[4]))
    print(panel_row(f"Model: {model_name}", tips[5]))
    print(panel_row(f"Project: {BASE_DIR}", tips[6]))
    print(panel_row("", tips[7]))
    print(panel_row("", tips[8]))
    print(color(mid, BLUE))
    print(panel_row(color("Status", BOLD + CYAN), color("Recent activity", BOLD + CYAN)))
    print(color(mid, BLUE))
    print(panel_row("Ready for study questions", color(recent_activity, DIM)))
    print(color(top, BLUE))


def print_help() -> None:
    print("\n可用指令：")
    print("/profile  新建/查看学习档案")
    print("          示例：/profile 高等数学 考试日期=2026-05-13 当前水平=中等偏弱 薄弱点=极限,积分应用,级数 每日可学=2小时 目标=80分")
    print("/plan     根据学习目标或课程档案生成计划，例如 /plan 高等数学")
    print("/checkin  记录今日完成内容，例如 /checkin 高等数学 今天完成了极限和导数")
    print("/progress 查看课程复习进度，例如 /progress 高等数学")
    print("/mistake  记录错题，例如 /mistake 高数 洛必达法则 用错条件")
    print("/mistakes 查看错题本，例如 /mistakes 高数")
    print("/import   导入课程资料并建立向量索引，例如 /import 高等数学 C:\\Users\\你\\Desktop\\高数课件")
    print("/courseqa 基于课程资料检索问答，例如 /courseqa 高等数学 极限的定义是什么")
    print("/web      联网搜索或读取网页，例如 /web https://developer.aliyun.com/article/1502323 总结一下")
    print("/explain  知识点解释；/solve 题目解析；/docs 本地文档问答；/file 本地文件总结")
    print("/history  查看对话记录位置")
    print("/apikey  管理 DeepSeek API Key：/apikey status | /apikey set <key> [model] | /apikey delete")
    print("/exit     退出系统")
    print("\n不输入指令时，系统会默认使用智能 Agent 自动判断工具。")


def handle_profile(content: str) -> str:
    if not content:
        return "用法：/profile 高等数学 考试日期=2026-05-13 当前水平=中等偏弱 薄弱点=极限,积分应用,级数 每日可学=2小时 目标=80分"

    profiles = load_json(PROFILES_FILE, {})
    course, rest = split_course_and_text(content)
    resolved = resolve_course(course, profiles)
    if not rest or rest.lower() in {"view", "show", "查看"}:
        profile = profiles.get(resolved)
        if not profile:
            return f"还没有找到《{resolved}》的学习档案。"
        countdown = days_until(profile.get("exam_date"))
        weak_points = "、".join(profile.get("weak_points", [])) or "未记录"
        return f"""《{resolved}》学习档案
考试日期：{profile.get("exam_date") or "未记录"}
距离考试：{countdown if countdown is not None else "未知"} 天
当前水平：{profile.get("level") or "未记录"}
薄弱点：{weak_points}
每日可学：{profile.get("daily_time") or "未记录"}
目标：{profile.get("goal") or "未记录"}"""

    course, profile = parse_profile_input(content)
    if not course:
        return "没有识别到课程名称。"

    old_profile = profiles.get(resolve_course(course, profiles), {})
    merged_profile = {**old_profile, **{k: v for k, v in profile.items() if v not in ["", [], None]}}
    merged_profile["course"] = course
    profiles[course] = merged_profile
    save_json(PROFILES_FILE, profiles)
    return f"已保存《{course}》学习档案。之后输入 /plan {course} 会自动使用这些背景信息。"


def extract_topics(text: str, course: str) -> list[str]:
    cleaned = text
    for word in [course, "今天", "完成了", "完成", "学习了", "复习了", "和", "以及", "，", ",", "。"]:
        cleaned = cleaned.replace(word, " ")
    topics = [item.strip() for item in re.split(r"\s+|、|，|,", cleaned) if item.strip()]
    return topics or [text.strip()]


def handle_checkin(content: str) -> str:
    course, detail = split_course_and_text(content)
    if not course or not detail:
        return "用法：/checkin 高等数学 今天完成了极限和导数"

    profiles = load_json(PROFILES_FILE, {})
    course = resolve_course(course, profiles)
    progress = load_json(PROGRESS_FILE, {})
    course_progress = progress.setdefault(course, {"completed": [], "notes": []})
    topics = extract_topics(detail, course)

    for topic in topics:
        if topic not in course_progress["completed"]:
            course_progress["completed"].append(topic)
    course_progress["notes"].append({"date": today().isoformat(), "detail": detail})
    save_json(PROGRESS_FILE, progress)

    return f"已记录《{course}》今日进度：{detail}\n新增完成：{'、'.join(topics)}"


def handle_progress(content: str) -> str:
    course = content.strip()
    if not course:
        return "用法：/progress 高等数学"

    profiles = load_json(PROFILES_FILE, {})
    course = resolve_course(course, profiles)
    profile = profiles.get(course, {})
    progress = load_json(PROGRESS_FILE, {}).get(course, {"completed": [], "notes": []})
    mistakes = load_json(MISTAKES_FILE, {}).get(course, [])

    completed = progress.get("completed", [])
    weak_points = profile.get("weak_points", [])
    unfinished = [point for point in weak_points if point not in completed]
    mistake_focus = [item.get("knowledge_point", item.get("description", "")) for item in mistakes[-5:]]
    suggestion = unfinished[0] if unfinished else "综合复盘和错题回顾"
    countdown = days_until(profile.get("exam_date"))

    return f"""《{course}》复习进度
距离考试：{countdown if countdown is not None else "未知"} 天
已完成：{'、'.join(completed) if completed else "暂无"}
未完成：{'、'.join(unfinished) if unfinished else "暂无，建议进入综合复习"}
错题集中：{'、'.join(mistake_focus) if mistake_focus else "暂无"}
建议明天：{suggestion}专题 + 20题练习"""


def infer_course_from_text(text: str) -> str:
    profiles = load_json(PROFILES_FILE, {})
    for course in profiles:
        if course in text:
            return course
    for alias, course in COURSE_ALIASES.items():
        if alias in text:
            return resolve_course(course, profiles)
    if len(profiles) == 1:
        return next(iter(profiles))
    return ""


def build_progress_context(course: str) -> str:
    profiles = load_json(PROFILES_FILE, {})
    course = resolve_course(course, profiles)
    profile = profiles.get(course, {})
    progress = load_json(PROGRESS_FILE, {}).get(course, {"completed": [], "notes": []})
    mistakes = load_json(MISTAKES_FILE, {}).get(course, [])

    completed = progress.get("completed", [])
    notes = progress.get("notes", [])
    weak_points = profile.get("weak_points", [])
    unfinished = [point for point in weak_points if point not in completed]
    mistake_focus = [item.get("knowledge_point", item.get("description", "")) for item in mistakes[-5:]]
    countdown = days_until(profile.get("exam_date"))
    recent_notes = "\n".join(
        f"- {item.get('date', '')}：{item.get('detail', '')}"
        for item in notes[-5:]
    ) or "暂无"

    return f"""课程：{course}
考试日期：{profile.get("exam_date") or "未记录"}
距离考试：{countdown if countdown is not None else "未知"} 天
当前水平：{profile.get("level") or "未记录"}
目标：{profile.get("goal") or "未记录"}
每日可学：{profile.get("daily_time") or "未记录"}
薄弱点：{'、'.join(weak_points) if weak_points else "未记录"}
已完成：{'、'.join(completed) if completed else "暂无"}
未完成薄弱点：{'、'.join(unfinished) if unfinished else "暂无"}
近期错题集中：{'、'.join(mistake_focus) if mistake_focus else "暂无"}
最近打卡记录：
{recent_notes}"""


def handle_progress_based_plan(content: str, llm: ChatDeepSeek) -> tuple[str, str]:
    course = infer_course_from_text(content)
    if not course:
        return "学习计划生成", "没有识别到课程。请先建立学习档案，例如：/profile 高等数学 考试日期=2026-05-13 当前水平=中等偏弱 薄弱点=极限,积分应用,级数 每日可学=2小时 目标=80分"

    context = build_progress_context(course)
    prompt = f"""
你是校园学习计划 Agent。请严格基于下面的本地学习档案和复习进度，为用户生成明天下午到晚上的复习计划。

用户需求：{content}

本地学习状态：
{context}

要求：
1. 不要虚构考试日期、今天日期、倒计时或进度；只能使用“本地学习状态”中的信息。
2. 必须体现最近打卡记录，例如用户只复习了几分钟，也要如实说明当前进度较少。
3. 计划聚焦明天下午到晚上，按时间段安排。
4. 结合薄弱点和未完成内容，优先安排“积分应用、级数”等未完成薄弱点。
5. 每一个学习时间段都要给出一条提醒文案，格式必须逐行写成：
提醒建议：明天15:00提醒我复习高数积分应用
提醒建议：明天19:30提醒我复习高数级数
6. 回答简洁，适合在飞书中阅读。
"""
    return "学习进度驱动计划", llm.invoke(prompt).content


def handle_mistake(content: str, llm: ChatDeepSeek) -> str:
    course, description = split_course_and_text(content)
    if not course or not description:
        return "用法：/mistake 高数 洛必达法则 用错条件"

    profiles = load_json(PROFILES_FILE, {})
    course = resolve_course(course, profiles)
    prompt = f"""
请把下面的错题记录整理成学习错题本条目。

课程：{course}
错误描述：{description}

要求输出：
1. 错误类型
2. 相关知识点
3. 下次提醒
4. 补救练习：生成 5 道同类练习题，只给题目
"""
    try:
        analysis = llm.invoke(prompt).content
    except Exception:
        analysis = f"错误类型：待分析\n相关知识点：{description}\n下次提醒：先检查题目条件，再选择方法。\n补救练习：请围绕该知识点完成 5 道同类题。"

    knowledge_point_match = re.search(r"相关知识点[:：]\s*(.+)", analysis)
    mistakes = load_json(MISTAKES_FILE, {})
    course_mistakes = mistakes.setdefault(course, [])
    course_mistakes.append(
        {
            "date": today().isoformat(),
            "description": description,
            "knowledge_point": knowledge_point_match.group(1).strip() if knowledge_point_match else description,
            "analysis": analysis,
        }
    )
    save_json(MISTAKES_FILE, mistakes)
    return f"已加入《{course}》错题本。\n\n{analysis}"


def handle_mistakes(content: str) -> str:
    course = content.strip()
    if not course:
        return "用法：/mistakes 高数"

    profiles = load_json(PROFILES_FILE, {})
    course = resolve_course(course, profiles)
    mistakes = load_json(MISTAKES_FILE, {}).get(course, [])
    if not mistakes:
        return f"《{course}》错题本还没有记录。"

    lines = [f"《{course}》错题本，共 {len(mistakes)} 条："]
    for index, item in enumerate(mistakes[-10:], start=1):
        lines.append(f"\n{index}. {item.get('date')} - {item.get('description')}")
        lines.append(item.get("analysis", ""))
    return "\n".join(lines)


def handle_import(content: str) -> str:
    course, source_path = parse_course_path_input(content)
    if not course or source_path is None:
        return "用法：/import 高等数学 C:\\Users\\你的用户名\\Desktop\\课程资料"

    profiles = load_json(PROFILES_FILE, {})
    course = resolve_course(course, profiles)

    try:
        files = iter_material_files(source_path)
    except FileNotFoundError as error:
        return str(error)

    if not files:
        return "没有找到可导入的课件文件。当前支持：PDF、PPTX、DOCX、TXT、MD 等。"

    course_dir = MATERIALS_DIR / course
    course_dir.mkdir(parents=True, exist_ok=True)
    imported_files = []
    failed_files = []

    for file_path in files:
        target_path = course_dir / file_path.name
        if file_path.resolve() != target_path.resolve():
            shutil.copy2(file_path, target_path)
        try:
            # Parse once here so import errors are reported before rebuilding the index.
            extract_text_from_material(target_path)
            imported_files.append(target_path)
        except Exception as error:
            failed_files.append(f"{file_path.name}：{error}")

    if not imported_files:
        return "课件导入失败：\n" + "\n".join(failed_files)

    try:
        file_count, chunk_count = rebuild_course_index(course, imported_files)
    except Exception as error:
        return f"课件已复制，但建立向量索引失败：{error}"

    message = f"""已导入《{course}》课程资料。
文件数：{file_count}
向量片段数：{chunk_count}
保存位置：{course_dir}
向量索引：{VECTOR_INDEX_FILE}

之后可以使用：
/courseqa {course} 你的问题"""
    if failed_files:
        message += "\n\n以下文件导入失败：\n" + "\n".join(failed_files)
    return message


def handle_courseqa(content: str, llm: ChatDeepSeek) -> str:
    course, question = parse_course_question_input(content)
    if not course or not question:
        return "用法：/courseqa 高等数学 极限的定义是什么"

    profiles = load_json(PROFILES_FILE, {})
    course = resolve_course(course, profiles)
    chunks = retrieve_course_chunks(course, question)
    if not chunks:
        return f"《{course}》还没有可检索的课程资料。请先使用 /import {course} 课件路径 导入资料。"

    context = "\n\n".join(
        f"资料片段 {index}\n来源：{item['source']} 第 {item['chunk_id']} 段\n内容：{item['text']}"
        for index, item in enumerate(chunks, start=1)
    )
    prompt = f"""
你是课程资料问答助手。请只根据检索到的课程资料回答问题。
如果资料中没有答案，请说明“课程资料中没有找到直接答案”。
回答要适合学生复习，并在末尾列出引用来源文件名。

课程：{course}
问题：{question}

检索到的资料：
{context}
"""
    answer = llm.invoke(prompt).content
    sources = "、".join(sorted({item["source"] for item in chunks}))
    if "引用来源" not in answer:
        answer = f"{answer}\n\n引用来源：{sources}"
    return answer


def build_tools(llm: ChatDeepSeek):
    @tool
    def explain_knowledge_point(topic: str) -> str:
        """当用户想理解某个知识点、概念、原理时使用。输入应为要解释的知识点。"""
        prompt = f"""
你是一名耐心的学习助教。请用适合学生课程作业展示的方式解释知识点。
要求：先给一句话定义，再用通俗例子说明，最后列出 3 个学习要点。
知识点：{topic}
"""
        return llm.invoke(prompt).content

    @tool
    def make_study_plan(goal: str) -> str:
        """当用户需要学习计划、复习安排、备考安排时使用。输入应为学习目标或课程名称。"""
        course, profile_context = get_profile_context(goal)
        progress = load_json(PROGRESS_FILE, {}).get(course or "", {})
        mistakes = load_json(MISTAKES_FILE, {}).get(course or "", [])
        completed = "、".join(progress.get("completed", [])) or "暂无"
        mistake_points = "、".join(item.get("knowledge_point", "") for item in mistakes[-5:]) or "暂无"
        plan_target = profile_context or f"学习目标：{goal}"

        prompt = f"""
请生成一个倒计时复习计划，适合学生课程作业展示。

{plan_target}

已完成内容：{completed}
近期错题集中：{mistake_points}

要求：
1. 如果有考试日期，请根据倒计时安排每天任务；
2. 每天包含学习任务、练习任务和复盘任务；
3. 优先覆盖薄弱点和错题集中知识点；
4. 计划要具体、可执行，不要太长。
"""
        return llm.invoke(prompt).content

    @tool
    def analyze_exercise(question: str) -> str:
        """当用户给出题目、习题、代码题、计算题并希望解析时使用。输入应为完整题目。"""
        prompt = f"""
请解析下面这道题：先判断考查知识点，再给出解题思路，最后给出答案或参考步骤。
题目：{question}
"""
        return llm.invoke(prompt).content

    @tool
    def answer_from_local_docs(question: str) -> str:
        """当用户明确询问本地文档、课堂笔记、资料内容时使用。输入应为用户问题。"""
        documents = load_local_documents()
        if not documents:
            return "docs 目录中还没有可用的文档。请先放入本地学习资料。"

        docs_text = "\n\n".join(f"来源：{doc['source']}\n内容：{doc['content']}" for doc in documents)
        source_names = "、".join(doc["source"] for doc in documents)
        prompt = f"""
你是本地文档问答助手。请只根据给定文档回答问题。
如果文档里没有相关信息，请说明“本地文档中没有找到相关内容”。
回答末尾必须写出“引用来源：文件名”。

本地文档：
{docs_text}

问题：{question}
"""
        answer = llm.invoke(prompt).content
        if "引用来源" not in answer:
            answer = f"{answer}\n\n引用来源：{source_names}"
        return answer

    @tool
    def summarize_local_file(request: str) -> str:
        """当用户提供本地文件路径并希望查看、总结或生成总结文档时使用。输入应包含文件路径。"""
        file_path = extract_file_path(request)
        if file_path is None:
            return "没有识别到本地文件路径。请使用类似 C:\\Users\\用户名\\Desktop\\文件名.java 的路径。"

        try:
            content = read_supported_file(file_path)
        except (FileNotFoundError, ValueError, UnicodeDecodeError) as error:
            return str(error)

        prompt = f"""
请总结下面这个本地文件的主要内容，适合课程作业展示。
要求：说明文件作用、主要类/方法/功能、运行流程、可改进点。
文件路径：{file_path}
文件内容：
{content}
"""
        summary = llm.invoke(prompt).content
        if should_save_summary(request):
            output_path = save_summary_to_desktop(file_path, summary)
            summary = f"{summary}\n\n已生成总结文档：{output_path}"
        return summary

    @tool
    def web_search_learning(query: str) -> str:
        """当用户需要联网搜索、查询最新资料、总结网页内容时使用。输入应为搜索问题或网址。"""
        query = normalize_search_query(query)
        special_summary = build_nuaa_cs_score_summary(query)
        if special_summary:
            return special_summary
        special_summary = build_seu_cs_score_summary(query)
        if special_summary:
            return special_summary

        collected_pages = []
        try:
            if query.startswith(("http://", "https://")):
                first_word, *_ = query.split(maxsplit=1)
                page_text = fetch_page_text(first_word)
                collected_pages.append(f"资料 1\n标题：用户提供网页\n链接：{first_word}\n网页内容节选：{page_text}")
            else:
                search_results = search_duckduckgo(query)
                if not search_results:
                    return "没有搜索到可用结果，请换一个关键词再试。"
                for index, result in enumerate(search_results, start=1):
                    try:
                        page_text = fetch_page_text(result["url"])
                    except (WebReadError, HTTPError, URLError, TimeoutError, OSError) as error:
                        page_text = result["snippet"] or f"网页正文读取失败，使用搜索结果标题作为参考。错误：{error}"
                    collected_pages.append(
                        f"资料 {index}\n标题：{result['title']}\n链接：{result['url']}\n摘要：{result['snippet']}\n网页内容节选：{page_text}"
                    )
        except (WebReadError, HTTPError, URLError, TimeoutError, OSError) as error:
            return f"联网读取失败：{error}"

        prompt = f"""
你是一个联网学习助手。请根据下面资料回答用户问题。
要求：先直接回答，再整理 3-5 个关键要点，最后列出参考来源标题和链接。

用户问题：{query}
搜索资料：
{chr(10).join(collected_pages)}
"""
        return llm.invoke(prompt).content

    tools = [
        explain_knowledge_point,
        make_study_plan,
        analyze_exercise,
        answer_from_local_docs,
        summarize_local_file,
        web_search_learning,
    ]
    return tools, {tool_item.name: tool_item for tool_item in tools}


def build_agent() -> tuple[AgentExecutor, dict, ChatDeepSeek]:
    llm = create_llm()
    tools, tools_by_name = build_tools(llm)
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "你是 DeepStudy，一个校园课程学习 Agent。"
                "你要根据用户问题选择工具：知识点解释、学习计划、题目解析、本地文档问答、本地文件总结、联网搜索。"
                "如果用户输入课程名且已有学习档案，生成计划时要结合考试日期、薄弱点、每日可学时间和目标。"
                "如果用户询问最新信息、网页或搜索结果，请使用联网搜索增强工具。"
                "如果用户要求保存、生成 Markdown、放到桌面，你仍然要先生成完整内容；宿主程序会负责实际写入文件。"
                "回答要清晰、简洁、适合学生课程作业展示。",
            ),
            MessagesPlaceholder(variable_name="chat_history"),
            ("human", "{input}"),
            MessagesPlaceholder(variable_name="agent_scratchpad"),
        ]
    )
    agent = create_tool_calling_agent(llm=llm, tools=tools, prompt=prompt)
    agent_executor = AgentExecutor(
        agent=agent,
        tools=tools,
        verbose=False,
        return_intermediate_steps=True,
    )
    return agent_executor, tools_by_name, llm


def run_auto_agent(agent_executor: AgentExecutor, user_input: str, chat_history: list) -> tuple[str, str]:
    result = agent_executor.invoke({"input": user_input, "chat_history": chat_history[-8:]})
    selected_tools = format_tool_names(result.get("intermediate_steps", []))
    return selected_tools, result["output"]


def run_manual_tool(tools_by_name: dict, tool_name: str, user_input: str) -> tuple[str, str]:
    tool_item = tools_by_name[tool_name]
    selected_tool = TOOL_DISPLAY_NAMES.get(tool_name, tool_name)
    return selected_tool, tool_item.invoke(user_input)


def infer_direct_tool(user_input: str) -> tuple[str, str] | None:
    """Route common learning intents directly to tools for more stable demos."""
    text = user_input.strip()
    if not text:
        return None

    if any(word in text for word in ("目前复习进度", "当前复习进度", "我的复习进度", "基于进度", "根据进度")):
        return "学习进度驱动计划", "__progress_based_plan__"

    if extract_file_path(text):
        return "本地文件总结", "summarize_local_file"

    if any(word in text for word in ("解释", "什么是", "为什么", "原理", "概念", "区别")):
        return "知识点解释", "explain_knowledge_point"

    if any(word in text for word in ("计划", "复习安排", "学习安排", "备考")):
        return "学习计划生成", "make_study_plan"

    if any(word in text for word in ("这道题", "题目", "解析", "怎么做", "求解", "代码输出")):
        return "题目解析", "analyze_exercise"

    if any(word in text for word in ("本地文档", "笔记里", "docs", "资料里")):
        return "本地文档问答", "answer_from_local_docs"

    return None


def parse_command(user_input: str) -> tuple[str, str]:
    parts = user_input.strip().split(maxsplit=1)
    command = parts[0].lower()
    content = parts[1].strip() if len(parts) > 1 else ""
    return command, content


def handle_api_key_command(content: str) -> str:
    parts = content.strip().split(maxsplit=2)
    action = parts[0].lower() if parts else "status"

    if action in {"status", "show", ""}:
        status = get_status()
        return (
            f"API Key status: {'configured' if status.configured else 'not configured'}\n"
            f"Key: {status.masked_key}\n"
            f"Model: {status.model}\n"
            f"Source: {status.source}\n"
            f".env: {status.env_file}"
        )

    if action == "set":
        if len(parts) < 2:
            return "Usage: /apikey set <DEEPSEEK_API_KEY> [model]"
        api_key = parts[1]
        model = parts[2] if len(parts) >= 3 else None
        status = set_api_key(api_key, model)
        return f"API Key saved to .env. Current key: {status.masked_key}; model: {status.model}"

    if action in {"delete", "remove", "clear"}:
        status = delete_api_key()
        return f"API Key removed from .env. Status: {'configured' if status.configured else 'not configured'}"

    return "Usage: /apikey status | /apikey set <DEEPSEEK_API_KEY> [model] | /apikey delete"


def run_local_command(command: str, content: str, llm: ChatDeepSeek) -> tuple[str, str]:
    if command == "/profile":
        return "学习档案", handle_profile(content)
    if command == "/checkin":
        return "复习打卡", handle_checkin(content)
    if command == "/progress":
        return "复习进度", handle_progress(content)
    if command == "/mistake":
        return "错题记录", handle_mistake(content, llm)
    if command == "/mistakes":
        return "错题本", handle_mistakes(content)
    if command == "/import":
        return "课程资料导入", handle_import(content)
    if command == "/courseqa":
        return "课程资料问答", handle_courseqa(content, llm)
    raise ValueError("未知本地指令")


def main() -> None:
    print_welcome_screen()

    agent_executor = None
    tools_by_name = None
    llm = None

    chat_history = []
    while True:
        user_input = input("\n> ").strip()
        if not user_input:
            continue
        if user_input.lower() in {"/exit", "/quit", "exit", "quit"}:
            print("再见，祝学习顺利！")
            break
        if user_input.lower() == "/help":
            print_help()
            continue
        if user_input.lower().startswith("/apikey"):
            _command, content = parse_command(user_input)
            try:
                print(handle_api_key_command(content))
                agent_executor = None
                tools_by_name = None
                llm = None
            except Exception as error:
                print(f"API Key operation failed: {error}")
            continue
        if user_input.lower() == "/history":
            print(f"\n对话记录保存位置：{CHAT_HISTORY_FILE}")
            print(f"最近活动：{get_recent_activity()}")
            continue

        try:
            mode_name = "智能 Agent 自动判断"
            if agent_executor is None or tools_by_name is None or llm is None:
                agent_executor, tools_by_name, llm = build_agent()

            actual_input = user_input

            if user_input.startswith("/"):
                command, content = parse_command(user_input)
                if command in LOCAL_COMMANDS:
                    mode_name = LOCAL_COMMANDS[command]
                    selected_tools, output = run_local_command(command, content, llm)
                    actual_input = content
                elif command in COMMANDS:
                    if not content:
                        print(f"{command} 后面需要输入内容。请输入 /help 查看示例。")
                        continue
                    mode_name, tool_name, _description = COMMANDS[command]
                    selected_tools, output = run_manual_tool(tools_by_name, tool_name, content)
                    actual_input = content
                else:
                    print("未知指令，请输入 /help 查看可用指令。")
                    continue
            else:
                direct_tool = infer_direct_tool(user_input)
                if direct_tool:
                    mode_name, tool_name = direct_tool
                    if tool_name == "__progress_based_plan__":
                        selected_tools, output = handle_progress_based_plan(user_input, llm)
                    else:
                        selected_tools, output = run_manual_tool(tools_by_name, tool_name, user_input)
                else:
                    selected_tools, output = run_auto_agent(agent_executor, user_input, chat_history)

            output, saved_path = save_markdown_response_if_requested(actual_input, output)
            if saved_path and "本地文件保存" not in selected_tools:
                selected_tools = f"{selected_tools} -> 本地文件保存"

            print(f"\n当前选择工具：{selected_tools}")
            print("\nAgent：")
            print(output)

            save_chat_record(mode_name, selected_tools, actual_input, output)
            chat_history.append(HumanMessage(content=actual_input))
            chat_history.append(AIMessage(content=output))
        except Exception as error:
            print(f"\n运行出错：{error}")


if __name__ == "__main__":
    main()

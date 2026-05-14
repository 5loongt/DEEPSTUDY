from __future__ import annotations

import json
import mimetypes
import os
import re
import threading
import time
import uuid
from datetime import datetime
from datetime import timedelta
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from pydantic import BaseModel

from agent_service import get_service, reset_service
from api_key_manager import delete_api_key, get_status, set_api_key
from main import (
    MATERIALS_DIR,
    SUPPORTED_FILE_EXTENSIONS,
    extract_text_from_material,
    rebuild_course_index,
    sanitize_filename,
)


load_dotenv()

app = FastAPI(
    title="DeepStudy API",
    description="FastAPI message interface for DeepStudy and Feishu integration.",
    version="1.0.0",
)

BASE_DIR = Path(__file__).parent
REMINDERS_FILE = BASE_DIR / "data" / "reminders.json"
FEISHU_EVENTS_LOG = BASE_DIR / "history" / "feishu_events.log"
RECENT_FEISHU_FILES_FILE = BASE_DIR / "data" / "feishu_recent_files.json"
PROCESSED_FEISHU_MESSAGES_FILE = BASE_DIR / "data" / "feishu_processed_messages.json"
DEFAULT_FEISHU_COURSE = "飞书导入"
FEISHU_IMPORT_DIR = MATERIALS_DIR / DEFAULT_FEISHU_COURSE
REMINDER_LOCK = threading.Lock()
FEISHU_DEDUPE_LOCK = threading.Lock()
REMINDER_WORKER_STARTED = False


def log_feishu_event(payload: dict[str, Any], note: str = "") -> None:
    FEISHU_EVENTS_LOG.parent.mkdir(exist_ok=True)
    record = {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "note": note,
        "payload": payload,
    }
    with FEISHU_EVENTS_LOG.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")


def load_reminders() -> list[dict[str, Any]]:
    if not REMINDERS_FILE.exists():
        return []
    try:
        return json.loads(REMINDERS_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def save_reminders(reminders: list[dict[str, Any]]) -> None:
    REMINDERS_FILE.parent.mkdir(exist_ok=True)
    REMINDERS_FILE.write_text(
        json.dumps(reminders, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_recent_feishu_files() -> dict[str, Any]:
    if not RECENT_FEISHU_FILES_FILE.exists():
        return {"by_user": {}, "by_message": {}}
    try:
        data = json.loads(RECENT_FEISHU_FILES_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"by_user": {}, "by_message": {}}
    data.setdefault("by_user", {})
    data.setdefault("by_message", {})
    return data


def save_recent_feishu_files(data: dict[str, Any]) -> None:
    RECENT_FEISHU_FILES_FILE.parent.mkdir(exist_ok=True)
    RECENT_FEISHU_FILES_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_processed_feishu_messages() -> dict[str, Any]:
    if not PROCESSED_FEISHU_MESSAGES_FILE.exists():
        return {"messages": {}}
    try:
        data = json.loads(PROCESSED_FEISHU_MESSAGES_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"messages": {}}
    data.setdefault("messages", {})
    return data


def save_processed_feishu_messages(data: dict[str, Any]) -> None:
    PROCESSED_FEISHU_MESSAGES_FILE.parent.mkdir(exist_ok=True)
    messages = data.get("messages", {})
    if len(messages) > 1000:
        sorted_items = sorted(
            messages.items(),
            key=lambda item: item[1].get("time", ""),
            reverse=True,
        )
        data["messages"] = dict(sorted_items[:1000])
    PROCESSED_FEISHU_MESSAGES_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def get_feishu_message_key(payload: dict[str, Any]) -> str | None:
    event = payload.get("event", {})
    message = event.get("message", {})
    message_id = message.get("message_id")
    if message_id:
        return f"message:{message_id}"
    event_id = payload.get("header", {}).get("event_id")
    if event_id:
        return f"event:{event_id}"
    return None


def mark_feishu_message_processing(payload: dict[str, Any]) -> bool:
    key = get_feishu_message_key(payload)
    if not key:
        return True

    with FEISHU_DEDUPE_LOCK:
        data = load_processed_feishu_messages()
        messages = data.setdefault("messages", {})
        if key in messages:
            return False
        messages[key] = {
            "time": datetime.now().isoformat(timespec="seconds"),
            "message_type": payload.get("event", {}).get("message", {}).get("message_type", ""),
        }
        save_processed_feishu_messages(data)
    return True


def is_stale_feishu_message(payload: dict[str, Any], max_age_minutes: int = 10) -> bool:
    message = payload.get("event", {}).get("message", {})
    create_time = message.get("create_time")
    if not create_time:
        return False

    try:
        created_at = datetime.fromtimestamp(int(create_time) / 1000)
    except (TypeError, ValueError, OSError):
        return False

    return datetime.now() - created_at > timedelta(minutes=max_age_minutes)


def remember_feishu_file(user_id: str, message_id: str, file_path: Path) -> None:
    record = {
        "course": DEFAULT_FEISHU_COURSE,
        "file_name": file_path.name,
        "path": str(file_path),
        "message_id": message_id,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }
    data = load_recent_feishu_files()
    data["by_user"][user_id] = record
    data["by_message"][message_id] = record
    save_recent_feishu_files(data)


def get_related_feishu_file(user_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    data = load_recent_feishu_files()
    message = payload.get("event", {}).get("message", {})
    for key in ("parent_id", "root_id"):
        message_id = message.get(key)
        if message_id and message_id in data["by_message"]:
            return data["by_message"][message_id]
    return data["by_user"].get(user_id)


def clean_feishu_text(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text)
    return text.strip()


def looks_like_recent_file_question(text: str) -> bool:
    file_words = (
        "这个文档",
        "这份文档",
        "这个文件",
        "这份文件",
        "这份资料",
        "刚才的文档",
        "刚才的文件",
        "刚刚的文档",
        "刚刚的文件",
        "上次文件",
        "上次文档",
        "上一次文件",
        "上一次文档",
        "之前的文件",
        "之前的文档",
        "上传的文件",
        "上传的文档",
    )
    return any(word in text for word in file_words) and looks_like_summary_request(text)


def looks_like_summary_request(text: str) -> bool:
    action_words = ("总结", "知识点", "概括", "讲了什么", "主要内容", "提炼", "归纳")
    return any(word in text for word in action_words)


def answer_recent_file_question(user_id: str, text: str, payload: dict[str, Any]) -> dict | None:
    text = clean_feishu_text(text)
    related_file = get_related_feishu_file(user_id, payload)
    if not related_file:
        return None

    message = payload.get("event", {}).get("message", {})
    is_file_reply = bool(message.get("parent_id") or message.get("root_id"))
    if (
        not looks_like_recent_file_question(text)
        and not (is_file_reply and looks_like_summary_request(text))
    ):
        return None

    file_path = Path(related_file.get("path", ""))
    if not file_path.exists():
        return {
            "tool": "飞书文件问答",
            "reply": "我记得你刚才发过文件，但本地文件已经不存在了。请重新发送一次文档。",
        }

    material_text = extract_text_from_material(file_path)
    if not material_text.strip():
        return {
            "tool": "飞书文件问答",
            "reply": f"文件 {file_path.name} 已找到，但没有解析出可总结的正文内容。",
        }

    prompt = f"""
你是学习资料总结助手。请根据用户刚发送的文档内容，总结适合复习的知识点。
要求：
1. 先用 1 句话说明文档主题；
2. 按条列出核心知识点；
3. 给出适合学生复习的重点提醒；
4. 末尾写明引用来源文件名。

用户需求：{text}
文件名：{file_path.name}

文档内容：
{material_text[:9000]}
"""
    answer = get_service().llm.invoke(prompt).content
    if "引用来源" not in answer:
        answer = f"{answer}\n\n引用来源：{file_path.name}"
    return {"tool": "飞书文件问答", "reply": answer}


def chinese_number_to_int(text: str) -> int | None:
    if text.isdigit():
        return int(text)
    mapping = {
        "零": 0,
        "一": 1,
        "二": 2,
        "两": 2,
        "三": 3,
        "四": 4,
        "五": 5,
        "六": 6,
        "七": 7,
        "八": 8,
        "九": 9,
        "十": 10,
    }
    if text in mapping:
        return mapping[text]
    if "十" in text:
        left, _, right = text.partition("十")
        tens = mapping.get(left, 1) if left else 1
        ones = mapping.get(right, 0) if right else 0
        return tens * 10 + ones
    return None


def parse_reminder_message(text: str) -> tuple[datetime, str] | None:
    text = text.strip()
    if text.startswith("/remind"):
        text = text.replace("/remind", "", 1).strip()

    minute_match = re.search(r"([0-9]+|[一二两三四五六七八九十]+)\s*分钟(?:之后|以后|后)(?:提醒我)?(.+)", text)
    if minute_match:
        minutes = chinese_number_to_int(minute_match.group(1))
        task = minute_match.group(2).strip(" ，,。")
        if minutes and task:
            return datetime.now() + timedelta(minutes=minutes), task

    hour_match = re.search(r"([0-9]+|[一二两三四五六七八九十]+|半)\s*小时(?:之后|以后|后)(?:提醒我)?(.+)", text)
    if hour_match:
        hours_text = hour_match.group(1)
        minutes = 30 if hours_text == "半" else (chinese_number_to_int(hours_text) or 0) * 60
        task = hour_match.group(2).strip(" ，,。")
        if minutes and task:
            return datetime.now() + timedelta(minutes=minutes), task

    tomorrow_time_match = re.search(
        r"明天\s*(上午|下午|晚上|中午)?\s*([0-9]{1,2}|[一二两三四五六七八九十]+)(?:[:：点]([0-9]{1,2}|半)?)?(?:分)?(?:提醒我)?(.+)",
        text,
    )
    if tomorrow_time_match:
        period = tomorrow_time_match.group(1) or ""
        hour = chinese_number_to_int(tomorrow_time_match.group(2))
        minute_text = tomorrow_time_match.group(3)
        task = tomorrow_time_match.group(4).strip(" ，,。")
        if hour is not None and task:
            minute = 30 if minute_text == "半" else int(minute_text or 0)
            if period in {"下午", "晚上"} and hour < 12:
                hour += 12
            if period == "中午" and hour < 11:
                hour += 12
            remind_date = datetime.now().date() + timedelta(days=1)
            return datetime.combine(remind_date, datetime.min.time()).replace(
                hour=hour,
                minute=minute,
            ), task

    return None


def create_feishu_reminder(open_id: str, text: str) -> str | None:
    parsed = parse_reminder_message(text)
    if not parsed:
        return None

    remind_at, task = parsed
    task = re.sub(r"[*_`#>]+", "", task).strip(" ，,。")
    reminder = {
        "id": str(uuid.uuid4()),
        "channel": "feishu",
        "open_id": open_id,
        "task": task,
        "remind_at": remind_at.isoformat(timespec="seconds"),
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "status": "pending",
    }
    with REMINDER_LOCK:
        reminders = load_reminders()
        reminders.append(reminder)
        save_reminders(reminders)

    return f"好的，我会在 {remind_at.strftime('%Y-%m-%d %H:%M')} 提醒你：{task}"


def create_feishu_reminder_from_agent_reply(open_id: str, reply: str) -> str | None:
    reminder_texts = [
        item.strip()
        for item in re.findall(r"提醒建议[:：]\s*(.+)", reply)
        if item.strip()
    ]
    if not reminder_texts:
        return None

    confirmations = []
    seen = set()
    for reminder_text in reminder_texts:
        reminder_text = re.sub(r"[*_`#>]+", "", reminder_text).strip(" ，,。")
        if reminder_text in seen:
            continue
        seen.add(reminder_text)
        confirmation = create_feishu_reminder(open_id, reminder_text)
        if confirmation:
            confirmations.append(confirmation)

    if not confirmations:
        return None
    if len(confirmations) == 1:
        return confirmations[0]
    return "已为你创建多个飞书提醒：\n" + "\n".join(f"- {item}" for item in confirmations)


def latest_pending_reminders(open_id: str) -> list[dict[str, Any]]:
    reminders = load_reminders()
    return [
        item
        for item in reminders
        if item.get("open_id") == open_id and item.get("status") == "pending"
    ]


def handle_more_reminders_request(open_id: str, text: str) -> str | None:
    if any(word in text for word in ("安排", "计划", "学习计划", "复习计划")):
        return None

    if not (
        ("提醒" in text or "发消息" in text or "告诉我" in text)
        and any(word in text for word in ("每到一个时间点", "每个时间点", "都发消息", "都提醒", "每到时间", "到时间点"))
    ):
        return None

    pending = latest_pending_reminders(open_id)
    if not pending:
        return (
            "可以，我支持飞书定时提醒。但目前还没有找到待提醒任务。\n"
            "你可以这样发：明天19:30提醒我复习高数积分应用"
        )

    lines = ["可以，我会按已创建的时间点给你发飞书消息。当前待提醒任务："]
    for item in sorted(pending, key=lambda x: x.get("remind_at", "")):
        remind_at = datetime.fromisoformat(item["remind_at"]).strftime("%Y-%m-%d %H:%M")
        lines.append(f"- {remind_at}：{item.get('task', '')}")

    lines.append("\n如果你想增加更多时间点，可以继续发：明天15:00提醒我复习高数积分应用。")
    return "\n".join(lines)


def reminder_worker() -> None:
    while True:
        try:
            now = datetime.now()
            changed = False
            with REMINDER_LOCK:
                reminders = load_reminders()
                due_reminders = [
                    item
                    for item in reminders
                    if item.get("status") == "pending"
                    and datetime.fromisoformat(item["remind_at"]) <= now
                ]
                for item in due_reminders:
                    item["status"] = "sending"
                if due_reminders:
                    save_reminders(reminders)
                    changed = True

            for item in due_reminders:
                ok = False
                try:
                    ok = send_feishu_text(item["open_id"], f"⏰ DeepStudy提醒：{item['task']}")
                except Exception as error:
                    log_feishu_event({"reminder": item}, f"reminder send failed: {error}")

                with REMINDER_LOCK:
                    reminders = load_reminders()
                    for saved in reminders:
                        if saved["id"] == item["id"]:
                            saved["status"] = "sent" if ok else "failed"
                            saved["sent_at"] = datetime.now().isoformat(timespec="seconds")
                    save_reminders(reminders)
                    changed = True

            if changed:
                log_feishu_event({"count": len(due_reminders)}, "reminder worker tick")
        except Exception as error:
            log_feishu_event({"error": str(error)}, "reminder worker error")
        time.sleep(5)


@app.on_event("startup")
def start_reminder_worker() -> None:
    global REMINDER_WORKER_STARTED
    if REMINDER_WORKER_STARTED:
        return
    thread = threading.Thread(target=reminder_worker, daemon=True)
    thread.start()
    REMINDER_WORKER_STARTED = True


class ChatRequest(BaseModel):
    user_id: str = "default"
    message: str


class ApiKeyRequest(BaseModel):
    api_key: str
    model: str | None = None


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "DeepStudy API", "api_key": get_status().to_dict()}


@app.get("/api-key")
def api_key_status() -> dict:
    return {"code": 0, "data": get_status().to_dict()}


@app.post("/api-key")
def api_key_save(request: ApiKeyRequest) -> dict:
    status = set_api_key(request.api_key, request.model)
    reset_service()
    return {"code": 0, "data": status.to_dict()}


@app.delete("/api-key")
def api_key_delete() -> dict:
    status = delete_api_key()
    reset_service()
    return {"code": 0, "data": status.to_dict()}


@app.get("/reminders")
def reminders() -> dict:
    return {"code": 0, "data": load_reminders()}


@app.post("/chat")
def chat(request: ChatRequest) -> dict:
    result = get_service().chat(request.user_id, request.message)
    return {"code": 0, "data": result}


def extract_feishu_text(payload: dict[str, Any]) -> tuple[str, str]:
    event = payload.get("event", {})
    sender = event.get("sender", {})
    message = event.get("message", {})

    user_id = (
        sender.get("sender_id", {}).get("open_id")
        or sender.get("sender_id", {}).get("user_id")
        or "feishu_user"
    )

    content = message.get("content", "")
    try:
        content_json = json.loads(content) if isinstance(content, str) else content
        text = clean_feishu_text(content_json.get("text", ""))
    except json.JSONDecodeError:
        text = clean_feishu_text(content)

    return user_id, text.strip()


def extract_feishu_file(payload: dict[str, Any]) -> tuple[str, str, str, str] | None:
    event = payload.get("event", {})
    sender = event.get("sender", {})
    message = event.get("message", {})

    if message.get("message_type") != "file":
        return None

    user_id = (
        sender.get("sender_id", {}).get("open_id")
        or sender.get("sender_id", {}).get("user_id")
        or "feishu_user"
    )
    message_id = message.get("message_id", "")
    content = message.get("content", "")

    try:
        content_json = json.loads(content) if isinstance(content, str) else content
    except json.JSONDecodeError:
        content_json = {}

    file_key = content_json.get("file_key", "")
    file_name = content_json.get("file_name") or f"{file_key}.file"
    if not message_id or not file_key:
        return None

    return user_id, message_id, file_key, file_name


def download_feishu_file(message_id: str, file_key: str, save_path: Path) -> None:
    token = get_feishu_tenant_access_token()
    if not token:
        raise RuntimeError("缺少飞书 tenant_access_token，请检查 FEISHU_APP_ID 和 FEISHU_APP_SECRET。")

    response = requests.get(
        f"https://open.feishu.cn/open-apis/im/v1/messages/{message_id}/resources/{file_key}",
        params={"type": "file"},
        headers={"Authorization": f"Bearer {token}"},
        stream=True,
        timeout=30,
    )
    if not response.ok:
        raise RuntimeError(f"飞书文件下载失败：HTTP {response.status_code}，{response.text[:300]}")

    save_path.parent.mkdir(parents=True, exist_ok=True)
    with save_path.open("wb") as file:
        for chunk in response.iter_content(chunk_size=1024 * 64):
            if chunk:
                file.write(chunk)


def build_feishu_file_reply(file_path: Path, file_count: int, chunk_count: int) -> str:
    return (
        f"已导入文件：{file_path.name}\n"
        f"课程资料库：{DEFAULT_FEISHU_COURSE}\n"
        f"索引结果：{file_count} 个文件，{chunk_count} 个文本片段\n"
        "你可以直接回复：总结一下知识点"
    )


def handle_feishu_file_message(payload: dict[str, Any]) -> dict:
    file_info = extract_feishu_file(payload)
    if not file_info:
        return {"code": 0, "msg": "not a file message"}

    user_id, message_id, file_key, file_name = file_info
    suffix = Path(file_name).suffix.lower()
    if suffix not in SUPPORTED_FILE_EXTENSIONS:
        reply = (
            f"已收到文件：{file_name}\n"
            "但当前还不支持这种格式。\n"
            "支持格式："
            + "、".join(sorted(SUPPORTED_FILE_EXTENSIONS))
        )
        sent = False
        try:
            sent = send_feishu_text(user_id, reply)
        except Exception as error:
            log_feishu_event(payload, f"unsupported file reply send failed: {error}")
        return {
            "code": 0,
            "msg": "unsupported file type",
            "data": {"sent_to_feishu": sent, "reply": reply},
        }

    safe_name = f"{sanitize_filename(Path(file_name).stem)}{suffix}"
    save_path = FEISHU_IMPORT_DIR / safe_name
    try:
        download_feishu_file(message_id, file_key, save_path)
        imported_files = [
            file
            for file in FEISHU_IMPORT_DIR.iterdir()
            if file.is_file() and file.suffix.lower() in SUPPORTED_FILE_EXTENSIONS
        ]
        file_count, chunk_count = rebuild_course_index(DEFAULT_FEISHU_COURSE, imported_files)
        remember_feishu_file(user_id, message_id, save_path)
        reply = build_feishu_file_reply(save_path, file_count, chunk_count)
        sent = False
        try:
            sent = send_feishu_text(user_id, reply)
        except Exception as error:
            log_feishu_event(payload, f"file reply send failed: {error}")
        log_feishu_event(
            {"file": str(save_path), "chunks": chunk_count},
            "file imported",
        )
        return {
            "code": 0,
            "msg": "file imported",
            "data": {"sent_to_feishu": sent, "reply": reply},
        }
    except Exception as error:
        reply = (
            f"文件已收到，但导入失败：{error}\n"
            "如果提示权限不足，请在飞书开放平台给应用增加“读取消息中的文件/资源”相关权限后重新发布版本。"
        )
        try:
            send_feishu_text(user_id, reply)
        except Exception:
            pass
        log_feishu_event(payload, f"file import failed: {error}")
        return {"code": 0, "msg": "file import failed", "data": {"reply": reply}}


def get_feishu_tenant_access_token() -> str | None:
    app_id = os.getenv("FEISHU_APP_ID")
    app_secret = os.getenv("FEISHU_APP_SECRET")
    if not app_id or not app_secret:
        return None

    response = requests.post(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        json={"app_id": app_id, "app_secret": app_secret},
        timeout=10,
    )
    response.raise_for_status()
    data = response.json()
    return data.get("tenant_access_token")


def send_feishu_text(open_id: str, text: str) -> bool:
    token = get_feishu_tenant_access_token()
    if not token:
        return False

    response = requests.post(
        "https://open.feishu.cn/open-apis/im/v1/messages",
        params={"receive_id_type": "open_id"},
        headers={"Authorization": f"Bearer {token}"},
        json={
            "receive_id": open_id,
            "msg_type": "text",
            "content": json.dumps({"text": text[:3900]}, ensure_ascii=False),
        },
        timeout=10,
    )
    response.raise_for_status()
    return True


def format_feishu_error(response: requests.Response) -> str:
    try:
        data = response.json()
    except ValueError:
        return f"HTTP {response.status_code}，{response.text[:500]}"

    code = data.get("code")
    message = data.get("msg") or data.get("message") or response.text[:500]
    log_id = data.get("error", {}).get("log_id") or response.headers.get("X-Tt-Logid")
    hint = ""
    if code == 99991672:
        hint = (
            "\n原因：飞书应用缺少文件上传权限。"
            "\n请在飞书开放平台为应用开通 im:resource:upload 或 im:resource 权限，"
            "然后发布版本/重新启用应用。"
        )
    log_text = f"\n飞书 log_id：{log_id}" if log_id else ""
    return f"HTTP {response.status_code}，code={code}，msg={message}{hint}{log_text}"


def upload_feishu_file(file_path: Path) -> str:
    token = get_feishu_tenant_access_token()
    if not token:
        raise RuntimeError("缺少飞书 tenant_access_token，请检查 FEISHU_APP_ID 和 FEISHU_APP_SECRET。")
    if not file_path.exists() or not file_path.is_file():
        raise FileNotFoundError(f"待发送文件不存在：{file_path}")
    if file_path.stat().st_size <= 0:
        raise ValueError(f"待发送文件为空：{file_path}")

    mime_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    with file_path.open("rb") as file:
        response = requests.post(
            "https://open.feishu.cn/open-apis/im/v1/files",
            headers={"Authorization": f"Bearer {token}"},
            data={"file_type": "stream", "file_name": file_path.name},
            files={"file": (file_path.name, file, mime_type)},
            timeout=30,
        )
    if not response.ok:
        raise RuntimeError(f"飞书文件上传失败：{format_feishu_error(response)}")
    data = response.json()
    if data.get("code", 0) != 0:
        raise RuntimeError(f"飞书文件上传失败：{data}")

    file_key = data.get("data", {}).get("file_key")
    if not file_key:
        raise RuntimeError(f"飞书文件上传失败：响应中没有 file_key，{data}")
    return file_key


def send_feishu_file(open_id: str, file_path: Path) -> bool:
    token = get_feishu_tenant_access_token()
    if not token:
        return False

    file_key = upload_feishu_file(file_path)
    response = requests.post(
        "https://open.feishu.cn/open-apis/im/v1/messages",
        params={"receive_id_type": "open_id"},
        headers={"Authorization": f"Bearer {token}"},
        json={
            "receive_id": open_id,
            "msg_type": "file",
            "content": json.dumps({"file_key": file_key}, ensure_ascii=False),
        },
        timeout=10,
    )
    if not response.ok:
        raise RuntimeError(f"飞书文件消息发送失败：{format_feishu_error(response)}")
    data = response.json()
    if data.get("code", 0) != 0:
        raise RuntimeError(f"飞书文件消息发送失败：{data}")
    return True


def build_feishu_saved_file_notice(result: dict[str, Any], file_path: Path) -> str:
    preview = result["reply"].split("已保存 Markdown 文件到桌面：", 1)[0].strip()
    if len(preview) > 1600:
        preview = preview[:1600].rstrip() + "\n\n……完整内容见附件 Markdown 文件。"

    return (
        f"已生成文档：{file_path.name}\n"
        f"当前选择工具：{result['tool']}\n"
        "我会把 Markdown 文件作为附件发给你。\n\n"
        f"内容预览：\n{preview}"
    )


def process_feishu_message(payload: dict[str, Any]) -> None:
    try:
        file_info = extract_feishu_file(payload)
        if file_info:
            handle_feishu_file_message(payload)
            return

        user_id, text = extract_feishu_text(payload)
        if not text:
            log_feishu_event(payload, "empty message ignored")
            return

        more_reminders_reply = handle_more_reminders_request(user_id, text)
        if more_reminders_reply:
            try:
                sent = send_feishu_text(user_id, more_reminders_reply)
                log_feishu_event(payload, f"more reminders reply sent: {sent}")
            except requests.RequestException as error:
                log_feishu_event(payload, f"more reminders reply send failed: {error}")
            except Exception as error:
                log_feishu_event(payload, f"more reminders reply send failed: {error}")
            return

        recent_file_result = answer_recent_file_question(user_id, text, payload)
        if recent_file_result:
            try:
                sent = send_feishu_text(user_id, recent_file_result["reply"])
                log_feishu_event(payload, f"recent file reply sent: {sent}")
            except requests.RequestException as error:
                log_feishu_event(payload, f"recent file reply send failed: {error}")
            except Exception as error:
                log_feishu_event(payload, f"recent file reply send failed: {error}")
            return

        reminder_reply = create_feishu_reminder(user_id, text)
        if reminder_reply:
            try:
                sent = send_feishu_text(user_id, reminder_reply)
                log_feishu_event(payload, f"reminder confirm sent: {sent}")
            except requests.RequestException as error:
                log_feishu_event(payload, f"reminder confirm send failed: {error}")
            except Exception as error:
                log_feishu_event(payload, f"reminder confirm send failed: {error}")
            return

        result = get_service().chat(user_id, text)
        auto_reminder_reply = None
        if "提醒" in text and "提醒建议" in result.get("reply", ""):
            auto_reminder_reply = create_feishu_reminder_from_agent_reply(user_id, result["reply"])
        try:
            saved_path = result.get("saved_path")
            if saved_path:
                file_path = Path(saved_path)
                text_sent = send_feishu_text(user_id, build_feishu_saved_file_notice(result, file_path))
                file_sent = send_feishu_file(user_id, file_path)
                log_feishu_event(
                    payload,
                    f"reply/file sent: text={text_sent}; file={file_sent}; tool: {result['tool']}; path={file_path}",
                )
            else:
                reply_text = result["reply"]
                if auto_reminder_reply:
                    reply_text = f"{reply_text}\n\n{auto_reminder_reply}"
                sent = send_feishu_text(user_id, reply_text)
                log_feishu_event(payload, f"reply sent: {sent}; tool: {result['tool']}")
        except requests.RequestException as error:
            log_feishu_event(payload, f"send failed: {error}")
            if result.get("saved_path"):
                try:
                    fallback = (
                        f"文档已生成，但飞书附件发送失败：{error}\n"
                        f"本地路径：{result['saved_path']}"
                    )
                    send_feishu_text(user_id, fallback)
                except Exception:
                    pass
        except Exception as error:
            log_feishu_event(payload, f"send failed: {error}")
            if result.get("saved_path"):
                try:
                    fallback = (
                        f"文档已生成，但飞书附件发送失败：{error}\n"
                        f"本地路径：{result['saved_path']}"
                    )
                    send_feishu_text(user_id, fallback)
                except Exception:
                    pass
    except Exception as error:
        log_feishu_event(payload, f"message processing failed: {error}")


@app.post("/feishu/webhook")
async def feishu_webhook(request: Request) -> dict:
    payload = await request.json()
    log_feishu_event(payload, "received")

    # Feishu URL verification challenge.
    if "challenge" in payload:
        log_feishu_event(payload, "challenge")
        return {"challenge": payload["challenge"]}

    if is_stale_feishu_message(payload):
        log_feishu_event(payload, "stale message ignored")
        return {"code": 0, "msg": "stale message ignored"}

    if not mark_feishu_message_processing(payload):
        log_feishu_event(payload, "duplicate message ignored")
        return {"code": 0, "msg": "duplicate message ignored"}

    thread = threading.Thread(target=process_feishu_message, args=(payload,), daemon=True)
    thread.start()
    log_feishu_event(payload, "accepted for background processing")
    return {"code": 0, "msg": "accepted"}

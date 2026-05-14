from __future__ import annotations

from functools import lru_cache

from langchain_core.messages import AIMessage, HumanMessage

import main as core


class DeepStudyService:
    """Shared message service for CLI adapters, Streamlit, FastAPI, and IM bots."""

    def __init__(self) -> None:
        self.agent_executor, self.tools_by_name, self.llm = core.build_agent()
        self.histories: dict[str, list] = {}

    @staticmethod
    def should_use_web_search(message: str) -> bool:
        web_words = ("查一下", "查询", "搜索", "联网", "网上", "官网", "历年", "分数线", "最新", "http://", "https://")
        return any(word in message for word in web_words)

    def chat(self, user_id: str, message: str) -> dict:
        user_id = user_id or "default"
        message = message.strip()
        history = self.histories.setdefault(user_id, [])
        mode_name = "智能 Agent 自动判断"
        actual_input = message

        if not message:
            return {
                "user_id": user_id,
                "mode": "空输入",
                "tool": "无",
                "reply": "请输入学习问题或 / 指令。",
            }

        if message.startswith("/"):
            command, content = core.parse_command(message)
            if command in core.LOCAL_COMMANDS:
                mode_name = core.LOCAL_COMMANDS[command]
                selected_tools, output = core.run_local_command(command, content, self.llm)
                actual_input = content
            elif command in core.COMMANDS:
                if not content:
                    return {
                        "user_id": user_id,
                        "mode": command,
                        "tool": "参数不足",
                        "reply": f"{command} 后面需要输入内容。",
                    }
                mode_name, tool_name, _description = core.COMMANDS[command]
                selected_tools, output = core.run_manual_tool(
                    self.tools_by_name,
                    tool_name,
                    content,
                )
                actual_input = content
            else:
                return {
                    "user_id": user_id,
                    "mode": "未知指令",
                    "tool": "无",
                    "reply": "未知指令，请使用 /help 或查看系统说明。",
                }
        else:
            if self.should_use_web_search(message):
                mode_name = "联网搜索增强"
                selected_tools, output = core.run_manual_tool(
                    self.tools_by_name,
                    "web_search_learning",
                    message,
                )
            else:
                direct_tool = core.infer_direct_tool(message)
                if direct_tool:
                    mode_name, tool_name = direct_tool
                    if tool_name == "__progress_based_plan__":
                        selected_tools, output = core.handle_progress_based_plan(message, self.llm)
                    else:
                        selected_tools, output = core.run_manual_tool(
                            self.tools_by_name,
                            tool_name,
                            message,
                        )
                else:
                    try:
                        selected_tools, output = core.run_auto_agent(
                            self.agent_executor,
                            message,
                            history,
                        )
                    except Exception as error:
                        if "reasoning_content" not in str(error):
                            raise
                        mode_name = "知识点解释"
                        selected_tools, output = core.run_manual_tool(
                            self.tools_by_name,
                            "explain_knowledge_point",
                            message,
                        )

        output, saved_path = core.save_markdown_response_if_requested(actual_input, output)
        if saved_path and "本地文件保存" not in selected_tools:
            selected_tools = f"{selected_tools} -> 本地文件保存"

        core.save_chat_record(mode_name, selected_tools, actual_input, output)
        history.append(HumanMessage(content=actual_input))
        history.append(AIMessage(content=output))

        return {
            "user_id": user_id,
            "mode": mode_name,
            "tool": selected_tools,
            "reply": output,
            "saved_path": str(saved_path) if saved_path else None,
        }


@lru_cache(maxsize=1)
def get_service() -> DeepStudyService:
    return DeepStudyService()


def reset_service() -> None:
    get_service.cache_clear()

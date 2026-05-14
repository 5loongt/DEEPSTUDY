# DeepStudy：校园课程学习 Agent

DeepStudy 是一个面向校园课程复习场景的学习 Agent。它使用 LangChain 构建 Agent，接入 DeepSeek API 作为大模型，并通过命令行提供学习档案、倒计时计划、进度追踪、错题本、课程资料导入、向量检索问答和联网搜索能力。

## 需求定位

校园痛点：学生期末复习时，常常需要反复说明课程背景、考试时间、薄弱点和目标分数，也难以持续追踪每天复习进度、错题和老师课件内容。

DeepStudy 的目标是保存课程学习状态，并把老师课件导入成可检索的课程资料库。学生之后只需要输入：

```text
/plan 高等数学
/courseqa 高等数学 极限的定义是什么？
```

系统就能自动结合学习档案、考试倒计时、复习进度、错题情况和课程资料生成回答。

## 功能

- 学习档案：保存课程、考试日期、当前水平、薄弱点、每日可学时间和目标
- 日期识别：支持 `2026-05-13`、`5月13号`、`期末还有14天`、`下周三考试`
- 倒计时计划：根据考试剩余天数自动生成复习安排
- 复习进度：记录每日 check-in，并查看已完成/未完成内容
- 错题本：记录错题，整理错误类型、知识点、下次提醒和补救练习
- 课程资料导入：支持导入 PDF、PPTX、DOCX、TXT、MD 等课件
- 本地向量检索：把课程资料切片并保存到 `data/vector_index.json`
- 课程资料问答：根据检索到的课件片段回答问题并给出引用来源
- 知识点解释、题目解析、本地文档问答、本地文件总结、联网搜索增强
- 自动保存 Markdown：用户要求“保存/放桌面/markdown”时，会把回答写入本地 `.md` 文件
- 对话记录保存：每次问答保存到 `history/chat_history.txt`

## 项目结构

```text
learning-agent/
├── data/
│   ├── profiles.json       # 自动生成：学习档案
│   ├── progress.json       # 自动生成：复习进度
│   ├── mistakes.json       # 自动生成：错题本
│   └── vector_index.json   # 自动生成：课程资料向量索引
├── docs/
│   └── notes.txt           # 示例本地学习资料
├── materials/
│   └── 课程名/             # 自动生成：导入后的课程资料
├── outputs/
│   └── *.md                # 自动生成：Markdown 输出文件
├── history/
│   └── chat_history.txt    # 自动生成：对话记录
├── main.py
├── agent_service.py
├── api_server.py
├── streamlit_app.py
├── README.md
├── report.md
└── requirements.txt
```

## 安装与配置

```bash
pip install -r requirements.txt
```

在项目根目录创建 `.env`：

```env
DEEPSEEK_API_KEY=你的 DeepSeek API Key
DEEPSEEK_MODEL=deepseek-chat
```

也可以通过系统自带的 API Key 管理入口配置，避免在代码中硬编码密钥：

```text
/apikey status
/apikey set <DEEPSEEK_API_KEY> [model]
/apikey delete
```

Streamlit 侧边栏提供 API Key 表单；FastAPI 提供 `/api-key` 的 GET、POST、DELETE 接口。详细说明见 `docs/API_KEY_MANAGEMENT.md`。

## 运行

命令行版本：

```bash
python main.py
```

Streamlit 简易界面：

```bash
streamlit run streamlit_app.py
```

FastAPI 消息接口：

```bash
uvicorn api_server:app --host 0.0.0.0 --port 8000
```

测试接口：

```bash
curl -X POST http://127.0.0.1:8000/chat ^
  -H "Content-Type: application/json" ^
  -d "{\"user_id\":\"test\",\"message\":\"/plan 高等数学\"}"
```

飞书事件回调地址：

```text
https://你的公网地址/feishu/webhook
```

如果要让系统主动回复飞书消息，需要在 `.env` 中配置：

```env
FEISHU_APP_ID=你的飞书应用 App ID
FEISHU_APP_SECRET=你的飞书应用 App Secret
```

## 核心指令

```text
/profile   新建/查看学习档案
/plan      根据学习目标或课程档案生成计划
/checkin   记录今日完成内容
/progress  查看课程复习进度
/mistake   记录错题
/mistakes  查看错题本
/import    导入课程资料并建立向量索引
/courseqa  基于课程资料检索问答
/web       联网搜索或读取网页
/explain   知识点解释
/solve     题目解析
/docs      本地文档问答
/file      本地文件总结
/history   查看对话记录位置
/exit      退出系统
```

如果自然语言中包含“保存”“放到桌面”“markdown”等需求，系统会在回答后自动写出 Markdown 文件。优先保存到桌面；如果桌面权限受限，会保存到项目内 `outputs/` 目录。

## 示例流程

### 1. 创建学习档案

```text
/profile 高等数学 考试日期=2026-05-13 当前水平=中等偏弱 薄弱点=极限,积分应用,级数 每日可学=2小时 目标=80分
```

查看档案：

```text
/profile 高等数学
```

### 2. 生成倒计时计划

```text
/plan 高等数学
```

系统会自动读取《高等数学》的学习档案、复习进度和错题情况，不需要每次重新解释背景。

### 3. 记录复习进度

```text
/checkin 高等数学 今天完成了极限和导数
/progress 高等数学
```

系统会输出类似：

```text
已完成：极限、导数
未完成：积分应用、级数
错题集中：洛必达法则
建议明天：积分应用专题 + 20题练习
```

### 4. 记录错题

```text
/mistake 高数 洛必达法则 用错条件
/mistakes 高数
```

系统会整理错误类型、相关知识点、下次提醒和补救练习。

### 5. 导入老师课件

支持导入单个文件或整个文件夹，文件类型包括：

```text
PDF、PPTX、DOCX、TXT、MD、PY、JAVA、HTML、CSS、JS
```

示例：

```text
/import 高等数学 C:\Users\14695\Desktop\高数课件
/import 高等数学 "C:\Users\14695\Desktop\高数第一章.pdf"
```

导入后系统会：

1. 把课件复制到 `materials/高等数学/`
2. 解析 PDF/PPTX/DOCX 等课件文本
3. 切分成多个资料片段
4. 计算本地向量
5. 保存到 `data/vector_index.json`

飞书接入后，也可以直接把 Word/PDF/PPT 文件发送给机器人。系统会下载文件，保存到 `materials/飞书导入/`，并自动建立“飞书导入”课程资料索引。

飞书文件导入后可以这样问：

```text
/courseqa 飞书导入 这份资料主要讲了什么？
/courseqa 飞书导入 总结一下实验步骤
把这个文档的知识点总结一下
```

### 6. 基于课程资料问答

```text
/courseqa 高等数学 极限的定义是什么？
/courseqa 高等数学 积分应用有哪些常见题型？
```

系统会先从向量索引中检索相关课件片段，再调用 DeepSeek 生成答案，并列出引用来源。

### 7. 联网搜索或总结网页

```text
/web LangChain Agent 最新用法
/web https://developer.aliyun.com/article/1502323 总结一下这个页面内容
```

## 与老师要求的对应关系

1. 需求分析：聚焦校园课程复习痛点，解决背景信息重复输入、复习进度不清、错题难整理、课件难检索的问题。
2. 功能设计：输入为 `/profile`、`/plan`、`/checkin`、`/progress`、`/mistake`、`/import`、`/courseqa` 等明确指令；处理逻辑为读取本地状态 + 规则解析 + 课程资料检索 + 大模型生成；输出为自然语言建议和本地 JSON 记录。
3. 模型集成：通过 DeepSeek API 调用大模型，并使用 LangChain 组织 Agent 和工具。
4. Agent 核心开发：
   - 感知：解析用户输入、指令、课程名、日期表达、文件路径和网页路径。
   - 决策：根据指令或 Agent 自动选择工具，并结合学习档案、进度、错题和课程资料状态。
   - 执行：返回自然语言响应，写入 `data/*.json`，导入课程资料，建立本地向量索引，生成本地文件，保存对话记录。
   - 交互实现：使用命令行界面和 `/指令` 交互。

## 说明

当前项目使用的是本地 JSON 向量索引，适合课程作业展示，优点是简单、透明、容易讲清楚。后续如果需要更专业的向量数据库，可以替换为 FAISS、Chroma 或 Milvus。

## 可扩展方向

- 加入 Streamlit 网页界面
- 支持多用户登录和多课程管理
- 使用 FAISS、Chroma 或 Milvus 替换本地 JSON 向量索引
- 增加课程资料批量管理和删除功能

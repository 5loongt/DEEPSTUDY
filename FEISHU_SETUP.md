# DeepStudy 接入飞书说明

## 1. 本地启动 FastAPI

```bash
uvicorn api_server:app --host 0.0.0.0 --port 8000
```

也可以直接双击或运行：

```text
start_api.bat
```

本地健康检查：

```text
http://127.0.0.1:8000/health
```

## 2. 测试统一消息接口

```bash
curl -X POST http://127.0.0.1:8000/chat ^
  -H "Content-Type: application/json" ^
  -d "{\"user_id\":\"test_user\",\"message\":\"/plan 高等数学\"}"
```

返回结构：

```json
{
  "code": 0,
  "data": {
    "user_id": "test_user",
    "mode": "学习计划生成",
    "tool": "学习计划生成",
    "reply": "..."
  }
}
```

## 3. 暴露公网地址

飞书事件回调需要公网 HTTPS 地址。可以使用：

- Cloudflare Tunnel
- ngrok
- 一台云服务器

假设公网地址是：

```text
https://your-domain.example.com
```

如果使用 Cloudflare Tunnel，可以运行：

```text
start_cloudflare_tunnel.bat
```

成功后终端会输出类似：

```text
https://xxxx.trycloudflare.com
```

飞书回调地址填写：

```text
https://your-domain.example.com/feishu/webhook
```

## 4. 飞书应用配置

在飞书开放平台创建企业自建应用。

需要配置：

1. 事件订阅 URL：`/feishu/webhook`
2. 订阅接收消息事件
3. 开启机器人能力
4. 给机器人发送消息权限
5. 如果要接收 Word/PDF/PPT 课件，还需要给应用增加读取消息资源/文件的权限，并在权限变更后重新发布版本

## 5. 环境变量

如果希望 DeepStudy 主动把回复发回飞书，需要在 `.env` 中配置：

```env
FEISHU_APP_ID=你的飞书应用 App ID
FEISHU_APP_SECRET=你的飞书应用 App Secret
```

如果不配置这两个变量，`/feishu/webhook` 仍会处理消息并在 HTTP 响应中返回 reply，但不会主动调用飞书 API 发消息。

## 6. 调用流程

```text
飞书用户发消息
↓
飞书事件回调到 /feishu/webhook
↓
api_server.py 提取用户 ID 和消息文本
↓
agent_service.py 调用 DeepStudy Agent
↓
DeepSeek 生成回复
↓
写入本地学习状态和对话记录
↓
调用飞书 API 回复消息
```

## 7. 飞书文件导入

现在可以直接在飞书聊天里给机器人发送课程文件。

支持格式：

```text
PDF、PPTX、DOCX、TXT、MD、PY、JAVA、HTML、CSS、JS
```

处理流程：

```text
飞书发送文件
↓
api_server.py 识别 message_type=file
↓
调用飞书消息资源接口下载文件
↓
保存到 materials/飞书导入/
↓
解析文件正文并重建课程资料索引
↓
机器人回复导入结果和内容预览
```

导入后可以继续在飞书中提问：

```text
/courseqa 飞书导入 这份资料主要讲了什么？
/courseqa 飞书导入 总结一下实验步骤
```

也可以在发送文件后直接说：

```text
把这个文档的知识点总结一下
这份资料主要讲了什么？
```

系统会记住当前飞书用户最近导入的文件，并把“这个文档”自动关联到刚才的文件。

如果机器人回复“权限不足”或文件下载失败，需要回到飞书开放平台检查应用权限，添加读取消息文件/资源相关权限，然后重新发布应用版本。

## 8. 飞书提醒功能

重启 `start_api.bat` 后，系统会启动一个后台提醒线程。

在飞书中可以直接发送：

```text
三分钟后提醒我复习高数
```

也可以使用指令：

```text
/remind 3分钟后 复习高数
/remind 半小时后 背考研英语单词
```

系统会先回复确认消息，到时间后主动发送：

```text
DeepStudy提醒：复习高数
```

提醒数据保存在：

```text
data/reminders.json
```

可以在浏览器查看当前提醒：

```text
http://127.0.0.1:8000/reminders
```

## 9. 注意事项

- 本地开发时必须使用公网隧道，否则飞书无法访问本机服务。
- 飞书长消息建议控制长度，当前代码会截取前 3900 个字符发送。
- 多用户通过飞书 open_id 区分聊天历史。
- 飞书文件会保存在 `materials/飞书导入/`，课程检索名也是“飞书导入”。
- 飞书平台配置细节可能随开放平台版本变化，以飞书开放平台后台为准。

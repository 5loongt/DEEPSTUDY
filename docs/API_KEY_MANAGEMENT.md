# API Key Management

DeepStudy stores the model key in the project `.env` file and never returns the
raw key from the UI or API. Status output only shows a masked value.

## CLI

```text
/apikey status
/apikey set <DEEPSEEK_API_KEY> [model]
/apikey delete
```

Example:

```text
/apikey set sk-xxxxxxxxxxxxxxxx deepseek-chat
```

## Streamlit

Open the sidebar, find **API Key**, enter `DEEPSEEK_API_KEY` and
`DEEPSEEK_MODEL`, then click **Save API Key**.

## FastAPI

```bash
curl http://127.0.0.1:8000/api-key

curl -X POST http://127.0.0.1:8000/api-key ^
  -H "Content-Type: application/json" ^
  -d "{\"api_key\":\"sk-xxxxxxxxxxxxxxxx\",\"model\":\"deepseek-chat\"}"

curl -X DELETE http://127.0.0.1:8000/api-key
```

The `/health` endpoint also includes the masked key status so deployments can
confirm whether the runtime has been configured.


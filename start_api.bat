@echo off
cd /d %~dp0
C:\Users\14695\AppData\Local\Programs\Python\Python310\python.exe -m uvicorn api_server:app --host 127.0.0.1 --port 8000

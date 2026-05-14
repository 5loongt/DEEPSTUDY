@echo off
cd /d %~dp0
echo Starting DeepStudy Streamlit...
echo Open this URL in your browser: http://127.0.0.1:8501
C:\Users\14695\AppData\Local\Programs\Python\Python310\python.exe -m streamlit run streamlit_app.py --server.port 8501 --server.headless true
echo.
echo Streamlit stopped. If there is an error above, copy it and send it to Codex.
pause

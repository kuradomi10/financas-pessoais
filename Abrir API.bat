@echo off
rem Liga a API REST do painel. De dois cliques neste arquivo.
rem Para desligar, feche esta janela (ou aperte Ctrl + C nela).
cd /d "%~dp0"
title Financas API
echo Ligando a API em http://127.0.0.1:8000  (so este computador consegue acessar)
echo Documentacao para testar as rotas: http://127.0.0.1:8000/docs
echo A chave de acesso fica no arquivo .api_chave desta pasta.
echo Deixe esta janela aberta enquanto usa a API.
echo.
".venv\Scripts\uvicorn.exe" api:app --host 127.0.0.1 --port 8000
echo.
echo A API foi desligada.
pause

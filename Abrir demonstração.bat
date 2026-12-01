@echo off
rem Abre o painel com DADOS DE MENTIRA (para mostrar o projeto). Seus dados de verdade nao sao tocados.
cd /d "%~dp0"
title Financas - demonstracao
echo Criando os dados de demonstracao...
".venv\Scripts\python.exe" demo\gerar_dados_demo.py
echo.
echo Abrindo a demonstracao em http://localhost:8502 (deixe esta janela aberta)
set DB_PATH=demo\demo.db
".venv\Scripts\streamlit.exe" run dashboard.py --server.port 8502
echo.
echo A demonstracao foi fechada.
pause

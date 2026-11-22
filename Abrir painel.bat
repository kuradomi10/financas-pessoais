@echo off
rem Abre o Painel Financeiro. De dois cliques neste arquivo.
rem Para fechar o painel, feche esta janela (ou aperte Ctrl + C nela).
cd /d "%~dp0"
title Painel Financeiro
echo Abrindo o painel... o navegador deve abrir sozinho em http://localhost:8501
echo Deixe esta janela aberta enquanto usa o painel.
echo.
".venv\Scripts\streamlit.exe" run dashboard.py
echo.
echo O painel foi fechado.
pause

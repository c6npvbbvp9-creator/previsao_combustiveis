@echo off
rem Cria tarefa diaria 09:30 no Agendador do Windows (rodar como admin uma vez)
schtasks /Create /TN "CVU Monitor" /TR "python \"%~dp0main.py\"" /SC DAILY /ST 09:30 /F

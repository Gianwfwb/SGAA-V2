@echo off
rem Inicia la plataforma en tu computadora (Windows). Los datos se guardan en el archivo plataforma\escuela.db
cd /d "%~dp0plataforma"

python --version >nul 2>&1
if errorlevel 1 (
  echo No se encontro Python. Instalalo desde python.org y marca "Add python.exe to PATH" durante la instalacion.
  goto fin
)

python -m pip install -q -r requirements.txt
if errorlevel 1 (
  echo No se pudo instalar con las versiones exactas; pruebo con las ultimas...
  python -m pip install -q fastapi uvicorn httpx tzdata openpyxl
  if errorlevel 1 goto fin
)

rem La primera vez pide el correo y la contrasena de la cuenta Owner (la que administra todas las escuelas).
python app.py --si-falta
if errorlevel 1 goto fin

set COOKIE_SECURE=0
set CORREO_EN_CONSOLA=1
echo.
echo Plataforma en http://localhost:8000  -  NO cierres esta ventana.
echo Los codigos de verificacion por correo aparecen aca.
start "" cmd /c "timeout /t 3 >nul & start http://localhost:8000"
python -m uvicorn app:app --port 8000
:fin
pause

@echo off
REM Install script for NUST FAQ Chatbot
REM This handles the tensorflow backend issue properly

echo.
echo ================================================================================
echo Installing NUST FAQ Chatbot Dependencies
echo ================================================================================
echo.

echo Step 1: Uninstalling conflicting packages...
call :run_pip uninstall transformers torch -y
call :run_pip uninstall tensorflow -y

echo Step 2: Installing PyTorch (CPU version - change to GPU if needed)...
call :run_pip install torch==2.0.0 torchvision torchaudio --index-url https://download.pytorch.org/whl/cpu

echo Step 3: Installing transformers...
call :run_pip install transformers==4.30.0

echo Step 4: Installing remaining dependencies...
call :run_pip install sentence-transformers==2.2.2 chromadb==0.3.21 ollama==0.0.11 python-dotenv==1.0.0

echo.
echo ================================================================================
echo Installation Complete!
echo ================================================================================
echo.
echo Next steps:
echo 1. Start Ollama in a new terminal: ollama serve
echo 2. Run: python index.py
echo 3. Run: python chat.py
echo.

goto :eof

:run_pip
for /f "tokens=*" %%i in ('where python') do set PYTHON_PATH=%%i
if "%PYTHON_PATH%"=="" (
    echo Error: Python not found
    exit /b 1
)
"%PYTHON_PATH%" -m pip %*
exit /b 0

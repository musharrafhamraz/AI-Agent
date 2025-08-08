@echo off
echo Setting up MCP Langchain Chatbot with PyQt5 UI...

REM Check if Python is installed
python --version > nul 2>&1
if %errorlevel% neq 0 (
    echo Python is not installed or not in PATH. Please install Python 3.9 or higher.
    exit /b 1
)

REM Check if virtual environment exists, create if not
if not exist .venv (
    echo Creating virtual environment...
    python -m venv .venv
    if %errorlevel% neq 0 (
        echo Failed to create virtual environment.
        exit /b 1
    )
)

REM Activate virtual environment and install dependencies
echo Activating virtual environment and installing dependencies...
call .venv\Scripts\activate.bat

echo Installing required packages...
pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo Failed to install dependencies.
    exit /b 1
)

REM Check if .env file exists, create template if not
if not exist .env (
    echo Creating .env file template...
    echo GROQ_API_KEY=your_api_key_here > .env
    echo Please edit the .env file and add your actual Groq API key.
)

echo Setup completed successfully!
echo To run the application, use: python chatbot_pyqt.py

pause
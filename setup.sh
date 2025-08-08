#!/bin/bash

echo "Setting up MCP Langchain Chatbot with PyQt5 UI..."

# Check if Python is installed
if ! command -v python3 &> /dev/null; then
    echo "Python 3 is not installed or not in PATH. Please install Python 3.9 or higher."
    exit 1
fi

# Check if virtual environment exists, create if not
if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
    if [ $? -ne 0 ]; then
        echo "Failed to create virtual environment."
        exit 1
    fi
fi

# Activate virtual environment and install dependencies
echo "Activating virtual environment and installing dependencies..."
source .venv/bin/activate

echo "Installing required packages..."
pip install -r requirements.txt
if [ $? -ne 0 ]; then
    echo "Failed to install dependencies."
    exit 1
fi

# Check if .env file exists, create template if not
if [ ! -f ".env" ]; then
    echo "Creating .env file template..."
    echo "GROQ_API_KEY=your_api_key_here" > .env
    echo "Please edit the .env file and add your actual Groq API key."
fi

echo "Setup completed successfully!"
echo "To run the application, use: python chatbot_pyqt.py"

read -p "Press Enter to continue..."
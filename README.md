# MCP Langchain Chatbot with PyQt5 UI

This desktop application provides a PyQt5-based user interface for interacting with an AI chatbot powered by Langchain and the Multi-server MCP (Machine Conversation Protocol) client. The application connects to various tool servers and provides a secure interface for approving tool usage by the AI.

## Features

- Modern PyQt5 user interface
- Integration with Groq's LLama3-70b model
- Connection to multiple tool servers (math, weather, Zapier)
- Tool interception system for user approval of AI actions
- Asynchronous processing for responsive UI

## Prerequisites

- Python 3.9+ installed
- Virtual environment (recommended)
- API key for Groq

## Installation

1. Clone or download this repository
2. Create and activate a virtual environment (recommended):

```bash
python -m venv .venv
.venv\Scripts\activate  # On Windows
source .venv/bin/activate  # On macOS/Linux
```

3. Install the required dependencies:

```bash
pip install -r requirements.txt
```

4. Create a `.env` file in the project root with your API key:

```
GROQ_API_KEY=your_api_key_here
```

## Running the Application

To start the application, run:

```bash
python chatbot_pyqt.py
```

## Usage

1. Type your message in the input field and press Enter or click Send
2. The AI will process your request and may ask to use tools
3. If a tool is requested, you'll see an approval prompt
4. Click Approve or Deny to control the AI's actions
5. View the tool connection status in the right panel

## Tool Servers

The application connects to the following tool servers:

- **Math Server**: A local Python-based math tool server
- **Weather Service**: An HTTP-based weather information service
- **Zapier**: Integration with Zapier's automation platform

## Architecture

The application uses a multi-threaded architecture to keep the UI responsive:

- Main thread: Handles the UI and user interactions
- Worker thread: Processes AI requests asynchronously
- Asyncio: Manages asynchronous operations for the agent and tools

## Security

All tool calls are intercepted and require explicit user approval before execution, ensuring that the AI cannot take actions without user consent.
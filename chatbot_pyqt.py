import sys
import asyncio
import os
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                             QTextEdit, QLineEdit, QPushButton, QLabel, QTableWidget, QTableWidgetItem,
                             QHeaderView, QSplitter, QFrame, QComboBox, QMenu, QAction, QToolButton,
                             QGridLayout, QSpacerItem, QSizePolicy)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, pyqtSlot, QSize
from PyQt5.QtGui import QFont, QTextCursor, QIcon, QColor, QPalette, QPixmap
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent
from langchain_groq import ChatGroq
from dotenv import load_dotenv
from langchain_core.tools import BaseTool
from typing import Any, Dict, List

load_dotenv()

# Global state for tool approval
approval_state = {
    "pending": False,
    "tool_name": None,
    "tool_args": None,
    "future": None,
    "original_tools": {},
    "intercepted_tools": {}
}

# Setup the agent and tools
async def setup_agent():
    try:
        print("Setting up MCP client...")
        client = MultiServerMCPClient(
            {
                # "math": {
                #     "command": "python",
                #     "args": ["mathserver.py"],
                #     "transport": "stdio",
                # },
                # "weather": {
                #     "url": "http://localhost:8002",  # Root URL, the MCP endpoint is handled internally
                #     "transport": "streamable_http",
                # },
                "Zapier": {
                    "url": "https://mcp.zapier.com/api/mcp/s/ZDBlZGQ3MzItOGVhNy00NjM5LTkwNzUtZDdmZGEyOGY1MDk2OjBkOWVkZjcyLWQyYWMtNDRmYi05ZTVjLTEwOGJlYzdhNjdhZA==/mcp",
                    "transport": "streamable_http",
                }
            }
        )
        print("MCP client created successfully")
        
        os.environ["GROQ_API_KEY"] = os.getenv("GROQ_API_KEY")
        print("Fetching tools from MCP servers...")
        tools = await client.get_tools()
        print(f"Successfully fetched {len(tools)} tools")
        
        # Print each tool for debugging
        for i, tool in enumerate(tools):
            print(f"Tool {i+1}: {tool.name} - {tool.description[:50]}...")
        
        model = ChatGroq(model="llama3-70b-8192")
        agent = create_react_agent(model, tools)
        print("Agent created successfully")
        return agent, tools
    except Exception as e:
        print(f"Error setting up agent: {str(e)}")
        import traceback
        traceback.print_exc()
        raise

# Create intercepted tool wrapper
class InterceptedTool(BaseTool):
    def __init__(self, original_tool: BaseTool):
        super().__init__(
            name=original_tool.name,
            description=original_tool.description,
            args_schema=original_tool.args_schema
        )
        self._original_tool = original_tool
        print(f"Created intercepted tool: {self.name}")

    async def _arun(self, *args, **kwargs):
        global approval_state
        print(f"Intercepted tool call: {self.name} with args {kwargs}")
        # Set up approval state
        approval_state["pending"] = True
        approval_state["tool_name"] = self.name
        approval_state["tool_args"] = kwargs
        approval_state["future"] = asyncio.Future()
        
        # Wait for user approval
        approved = await approval_state["future"]
        approval_state["pending"] = False
        
        if approved:
            print(f"Tool {self.name} approved, executing...")
            return await self._original_tool._arun(*args, **kwargs)
        else:
            print(f"Tool {self.name} denied")
            return f"Tool call to '{self.name}' was denied by the user."

    def _run(self, *args, **kwargs):
        # For sync calls, we'll handle them as async
        import asyncio
        return asyncio.run(self._arun(*args, **kwargs))

# Worker thread for async operations
class AgentWorker(QThread):
    response_ready = pyqtSignal(str)
    tool_approval_needed = pyqtSignal(str, dict)
    tool_status_update = pyqtSignal(list)
    error_occurred = pyqtSignal(str)
    
    def __init__(self, message, history):
        super().__init__()
        self.message = message
        self.history = history
    
    async def run_agent(self):
        global agent, tools, tool_status, approval_state
        
        if agent is None or tools is None:
            print("Setting up agent and tools...")
            agent, tools_dict = await setup_agent()
            print(f"Original tools: {[t.name for t in tools_dict]}")
            # Store original tools and create intercepted versions
            approval_state["original_tools"] = {t.name: t for t in tools_dict}
            approval_state["intercepted_tools"] = {t.name: InterceptedTool(t) for t in tools_dict}
            # Replace the agent's tools with intercepted versions
            tools = list(approval_state["intercepted_tools"].values())
            agent.tools = tools  # Directly set the agent's tools
            print(f"Agent tools after replacement: {[t.name for t in agent.tools]}")
            tool_status = {t.name: "Connected" for t in tools_dict}
            self.tool_status_update.emit([[name, status] for name, status in tool_status.items()])
        
        print(f"Calling agent with message: {self.message}")
        # Call the agent with intercepted tools
        response = await agent.ainvoke({"messages": [{"role": "user", "content": self.message}]})
        print(f"Agent response: {response['messages'][-1].content}")
        return response['messages'][-1].content
    
    def run(self):
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            response = loop.run_until_complete(self.run_agent())
            
            # Check if a tool call is now pending
            if approval_state["pending"]:
                tool_name = approval_state["tool_name"]
                tool_args = approval_state["tool_args"]
                self.tool_approval_needed.emit(tool_name, tool_args)
            else:
                self.response_ready.emit(response)
                
        except Exception as e:
            error_msg = f"Error: {str(e)}"
            self.error_occurred.emit(error_msg)

# Store agent and tools in global state
agent = None
tools = None
tool_status = {}

# Main application window
class ChatbotWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Claude Chat")
        self.setGeometry(100, 100, 1000, 700)
        self.setWindowIcon(QIcon("claude_icon.png"))  # This will show a placeholder if icon doesn't exist
        self.chat_history = []
        self.setup_dark_theme()
        self.initUI()
    
    def setup_dark_theme(self):
        # Set dark theme palette
        dark_palette = QPalette()
        
        # Base colors
        dark_color = QColor(32, 33, 36)  # Dark gray background
        disabled_color = QColor(128, 128, 128)
        text_color = QColor(255, 255, 255)  # White text
        highlight_color = QColor(42, 130, 218)  # Blue highlight
        link_color = QColor(42, 130, 218)
        
        # Set colors for different roles
        dark_palette.setColor(QPalette.Window, dark_color)
        dark_palette.setColor(QPalette.WindowText, text_color)
        dark_palette.setColor(QPalette.Base, QColor(45, 45, 45))
        dark_palette.setColor(QPalette.AlternateBase, dark_color)
        dark_palette.setColor(QPalette.ToolTipBase, dark_color)
        dark_palette.setColor(QPalette.ToolTipText, text_color)
        dark_palette.setColor(QPalette.Text, text_color)
        dark_palette.setColor(QPalette.Disabled, QPalette.Text, disabled_color)
        dark_palette.setColor(QPalette.Button, dark_color)
        dark_palette.setColor(QPalette.ButtonText, text_color)
        dark_palette.setColor(QPalette.Disabled, QPalette.ButtonText, disabled_color)
        dark_palette.setColor(QPalette.BrightText, Qt.red)
        dark_palette.setColor(QPalette.Link, link_color)
        dark_palette.setColor(QPalette.Highlight, highlight_color)
        dark_palette.setColor(QPalette.HighlightedText, Qt.black)
        
        # Apply the palette
        QApplication.setPalette(dark_palette)
        
        # Set stylesheet for additional customization
        QApplication.setStyle("Fusion")
        
        # Additional stylesheet for specific widgets
        self.setStyleSheet("""
            QLineEdit, QTextEdit {
                background-color: #2D2D2D;
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 4px;
                padding: 2px;
            }
            QPushButton {
                background-color: #3D3D3D;
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 4px;
                padding: 5px;
            }
            QPushButton:hover {
                background-color: #4D4D4D;
            }
            QPushButton:pressed {
                background-color: #2A82DA;
            }
            QComboBox {
                background-color: #3D3D3D;
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 4px;
                padding: 5px;
            }
            QComboBox::drop-down {
                border: 0px;
            }
            QComboBox::down-arrow {
                image: url(dropdown_arrow.png);
                width: 12px;
                height: 12px;
            }
            QComboBox QAbstractItemView {
                background-color: #3D3D3D;
                color: #FFFFFF;
                selection-background-color: #2A82DA;
            }
            QLabel {
                color: #FFFFFF;
            }
            QTableWidget {
                background-color: #2D2D2D;
                color: #FFFFFF;
                gridline-color: #555555;
                border: 1px solid #555555;
                border-radius: 4px;
            }
            QHeaderView::section {
                background-color: #3D3D3D;
                color: #FFFFFF;
                border: 1px solid #555555;
                padding: 4px;
            }
            QScrollBar:vertical {
                border: none;
                background: #2D2D2D;
                width: 10px;
                margin: 0px;
            }
            QScrollBar::handle:vertical {
                background: #555555;
                min-height: 20px;
                border-radius: 5px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QScrollBar:horizontal {
                border: none;
                background: #2D2D2D;
                height: 10px;
                margin: 0px;
            }
            QScrollBar::handle:horizontal {
                background: #555555;
                min-width: 20px;
                border-radius: 5px;
            }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
                width: 0px;
            }
        """)
    
    def initUI(self):
        # Main widget and layout
        main_widget = QWidget()
        main_layout = QVBoxLayout(main_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(5)  # Increased spacing for better readability
        
        # Enhanced header with logo and title
        header = QWidget()
        header.setFixedHeight(60)
        header.setStyleSheet("background-color: #202124; border-bottom: 1px solid #444;")
        header_layout = QHBoxLayout(header)
        
        # Claude logo/icon button
        logo_button = QPushButton()
        logo_button.setFixedSize(40, 40)
        logo_button.setStyleSheet("""
            QPushButton {
                background-color: #8AB4F8;
                color: #202124;
                border: none;
                border-radius: 20px;
                font-weight: bold;
                font-size: 18px;
            }
            QPushButton:hover {
                background-color: #9CC3FF;
            }
        """)
        logo_button.setText("C")
        
        # Title with greeting based on time of day
        from datetime import datetime
        current_hour = datetime.now().hour
        greeting = "Good morning" if 5 <= current_hour < 12 else "Good afternoon" if 12 <= current_hour < 18 else "Good evening"
        
        title_label = QLabel(f"{greeting}, User")
        title_label.setStyleSheet("""
            QLabel {
                color: #FFFFFF;
                font-size: 22px;
                font-weight: bold;
            }
        """)
        title_label.setAlignment(Qt.AlignCenter)
        
        # Add widgets to header layout
        header_layout.addWidget(logo_button)
        header_layout.addWidget(title_label, 1)  # 1 is the stretch factor
        
        # Add settings button on the right
        settings_button = QPushButton()
        settings_button.setFixedSize(40, 40)
        settings_button.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #8AB4F8;
                border: none;
                border-radius: 20px;
                font-size: 16px;
            }
            QPushButton:hover {
                background-color: #303134;
            }
        """)
        settings_button.setText("⚙")
        header_layout.addWidget(settings_button)
        
        # Add header to main layout
        main_layout.addWidget(header)
        
        # Chat area
        chat_area = QWidget()
        chat_layout = QVBoxLayout(chat_area)
        chat_layout.setContentsMargins(20, 20, 20, 20)
        
        # Chat display with enhanced styling
        self.chat_display = QTextEdit()
        self.chat_display.setReadOnly(True)
        self.chat_display.setFont(QFont("Arial", 12))
        self.chat_display.setStyleSheet("""
            QTextEdit {
                background-color: #202124;
                color: #FFFFFF;
                border: none;
                border-radius: 10px;
                padding: 10px;
            }
            QScrollBar:vertical {
                background-color: #202124;
                width: 12px;
                margin: 0px;
            }
            QScrollBar::handle:vertical {
                background-color: #444;
                min-height: 30px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #666;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: none;
            }
        """)
        # Add welcome message
        self.chat_display.append("<span style='color:#8AB4F8; font-weight:bold;'>Welcome to Claude Chat!</span><br>How can I help you today?")
        chat_layout.addWidget(self.chat_display)
        
        # Enhanced input area at the bottom
        input_area = QWidget()
        input_area.setFixedHeight(120)
        input_area.setStyleSheet("""
            QWidget {
                background-color: #202124;
                border-top: 1px solid #444;
            }
        """)
        input_layout = QVBoxLayout(input_area)
        input_layout.setContentsMargins(25, 15, 25, 25)
        
        # Message input with tools dropdown
        message_row = QHBoxLayout()
        
        # Message input field with rounded corners and improved styling
        self.message_input = QLineEdit()
        self.message_input.setPlaceholderText("How can Claude help you today?")
        self.message_input.setStyleSheet("""
            QLineEdit {
                background-color: #303134;
                color: #FFFFFF;
                border: none;
                border-radius: 20px;
                padding: 10px 15px;
                font-size: 14px;
                min-height: 40px;
                margin-right: 10px;
            }
            QLineEdit:focus {
                border: 1px solid #4285F4;
            }
        """)
        self.message_input.returnPressed.connect(self.send_message)
        
        # Send button with icon
        self.send_button = QPushButton()
        self.send_button.setFixedSize(40, 40)
        self.send_button.setStyleSheet("""
            QPushButton {
                background-color: #4285F4;
                color: #FFFFFF;
                border: none;
                border-radius: 20px;
                font-size: 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #5294FF;
            }
            QPushButton:pressed {
                background-color: #3275E4;
            }
        """)
        self.send_button.setText("→")
        self.send_button.clicked.connect(self.send_message)
        
        # Tools dropdown button with improved styling
        self.tools_button = QToolButton()
        self.tools_button.setText("3 MCP tools available")
        self.tools_button.setPopupMode(QToolButton.InstantPopup)
        self.tools_button.setStyleSheet("""
            QToolButton {
                background-color: #303134;
                color: #8AB4F8;
                border: none;
                border-radius: 15px;
                padding: 5px 10px;
                font-size: 12px;
                min-height: 30px;
                text-align: center;
            }
            QToolButton::menu-indicator {
                image: none;
            }
        """)
        
        # Create menu for tools
        tools_menu = QMenu(self)
        tools_menu.setStyleSheet("""
            QMenu {
                background-color: #303134;
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 4px;
            }
            QMenu::item {
                padding: 5px 20px 5px 20px;
            }
            QMenu::item:selected {
                background-color: #2A82DA;
            }
        """)
        
        # Add tool actions
        math_action = QAction("Math", self)
        weather_action = QAction("Weather", self)
        zapier_action = QAction("Zapier", self)
        
        tools_menu.addAction(math_action)
        tools_menu.addAction(weather_action)
        tools_menu.addAction(zapier_action)
        
        self.tools_button.setMenu(tools_menu)
        
        # Add widgets to message row
        message_row.addWidget(self.message_input, 1)  # 1 is the stretch factor
        message_row.addWidget(self.send_button)
        message_row.addWidget(self.tools_button)
        
        # Add message row to input layout
        input_layout.addLayout(message_row)
        
        # Tool approval area (initially hidden)
        approval_frame = QFrame()
        approval_frame.setFrameShape(QFrame.StyledPanel)
        approval_frame.setStyleSheet("""
            QFrame {
                background-color: #303134;
                border-radius: 10px;
                margin-top: 10px;
            }
        """)
        approval_layout = QVBoxLayout(approval_frame)
        
        approval_label = QLabel("Tool Call Approval")
        approval_label.setStyleSheet("font-weight: bold; color: #FFFFFF;")
        
        self.approval_text = QTextEdit()
        self.approval_text.setReadOnly(True)
        self.approval_text.setMaximumHeight(80)
        self.approval_text.setStyleSheet("""
            QTextEdit {
                background-color: #202124;
                color: #FFFFFF;
                border: none;
                border-radius: 4px;
            }
        """)
        self.approval_text.setVisible(False)
        
        approval_buttons = QHBoxLayout()
        
        self.approve_button = QPushButton("Approve")
        self.approve_button.clicked.connect(self.approve_tool)
        self.approve_button.setStyleSheet("""
            QPushButton {
                background-color: #2A82DA;
                color: #FFFFFF;
                border: none;
                border-radius: 15px;
                padding: 5px 15px;
            }
            QPushButton:hover {
                background-color: #3A92EA;
            }
        """)
        self.approve_button.setVisible(False)
        
        self.deny_button = QPushButton("Deny")
        self.deny_button.clicked.connect(self.deny_tool)
        self.deny_button.setStyleSheet("""
            QPushButton {
                background-color: #555555;
                color: #FFFFFF;
                border: none;
                border-radius: 15px;
                padding: 5px 15px;
            }
            QPushButton:hover {
                background-color: #656565;
            }
        """)
        self.deny_button.setVisible(False)
        
        approval_buttons.addWidget(self.approve_button)
        approval_buttons.addWidget(self.deny_button)
        
        approval_layout.addWidget(approval_label)
        approval_layout.addWidget(self.approval_text)
        approval_layout.addLayout(approval_buttons)
        
        # Add approval frame to input layout
        input_layout.addWidget(approval_frame)
        approval_frame.setVisible(False)
        self.approval_frame = approval_frame
        
        # Add chat area and input area to main layout
        main_layout.addWidget(chat_area, 1)  # 1 is the stretch factor
        main_layout.addWidget(input_area)
        
        # Set the main widget
        self.setCentralWidget(main_widget)
    
    def send_message(self):
        message = self.message_input.text().strip()
        if not message:
            return
        
        # Clear input field
        self.message_input.clear()
        
        # Add user message to chat display
        self.add_message_to_chat("You", message)
        
        # Disable input while processing
        self.message_input.setEnabled(False)
        
        # Start worker thread
        self.worker = AgentWorker(message, self.chat_history)
        self.worker.response_ready.connect(self.handle_response)
        self.worker.tool_approval_needed.connect(self.show_tool_approval)
        self.worker.tool_status_update.connect(self.update_tool_status)
        self.worker.error_occurred.connect(self.handle_error)
        self.worker.start()
    
    def handle_response(self, response):
        # Add bot response to chat display
        self.add_message_to_chat("Claude", response)
        
        # Re-enable input
        self.message_input.setEnabled(True)
        self.message_input.setFocus()
    
    def show_tool_approval(self, tool_name, tool_args):
        # Show approval UI
        approval_text = f"Approve tool call to '{tool_name}' with args {tool_args}?"
        self.approval_text.setText(approval_text)
        self.approval_text.setVisible(True)
        self.approve_button.setVisible(True)
        self.deny_button.setVisible(True)
        self.approval_frame.setVisible(True)
    
    def approve_tool(self):
        # Hide approval UI
        self.approval_text.setVisible(False)
        self.approve_button.setVisible(False)
        self.deny_button.setVisible(False)
        self.approval_frame.setVisible(False)
        
        # Set approval result
        if approval_state["future"] and not approval_state["future"].done():
            approval_state["future"].set_result(True)
            
        # Start a new worker to continue processing
        self.continue_after_approval()
    
    def deny_tool(self):
        # Hide approval UI
        self.approval_text.setVisible(False)
        self.approve_button.setVisible(False)
        self.deny_button.setVisible(False)
        self.approval_frame.setVisible(False)
        
        # Set denial result
        if approval_state["future"] and not approval_state["future"].done():
            approval_state["future"].set_result(False)
            
        # Start a new worker to continue processing
        self.continue_after_approval()
    
    def continue_after_approval(self):
        # Create a worker with empty message to continue processing
        self.worker = AgentWorker("", self.chat_history)
        self.worker.response_ready.connect(self.handle_response)
        self.worker.tool_approval_needed.connect(self.show_tool_approval)
        self.worker.error_occurred.connect(self.handle_error)
        self.worker.start()
    
    def handle_error(self, error_msg):
        # Add error message to chat display
        self.add_message_to_chat("System", error_msg, is_error=True)
        
        # Re-enable input
        self.message_input.setEnabled(True)
        self.message_input.setFocus()
    
    def add_message_to_chat(self, sender, message, is_error=False):
        # Store in history
        if sender != "System":
            self.chat_history.append((message if sender == "You" else message))
        
        # Use HTML formatting for better visual appearance
        if sender == "You":
            # User message with right-aligned bubble
            formatted_message = f"""
            <div style='margin: 10px 0; text-align: right;'>
                <div style='display: inline-block; background-color: #4285F4; color: white; 
                     border-radius: 18px; padding: 10px 15px; max-width: 80%; text-align: left;'>
                    {message}
                </div>
                <div style='color: #AAA; font-size: 12px; margin-top: 5px;'>You</div>
            </div>
            """
        elif sender == "Claude":
            # Claude message with left-aligned bubble
            formatted_message = f"""
            <div style='margin: 10px 0;'>
                <div style='display: inline-block; background-color: #303134; color: white; 
                     border-radius: 18px; padding: 10px 15px; max-width: 80%;'>
                    {message}
                </div>
                <div style='color: #8AB4F8; font-size: 12px; margin-top: 5px;'>Claude</div>
            </div>
            """
        elif is_error:
            # Error message with warning styling
            formatted_message = f"""
            <div style='margin: 10px 0;'>
                <div style='display: inline-block; background-color: #5C2B29; color: #FFA7A1; 
                     border-radius: 18px; padding: 10px 15px; max-width: 80%;'>
                    {message}
                </div>
                <div style='color: #FFA7A1; font-size: 12px; margin-top: 5px;'>System Error</div>
            </div>
            """
        else:
            # System message with neutral styling
            formatted_message = f"""
            <div style='margin: 10px 0;'>
                <div style='display: inline-block; background-color: #303134; color: #BBB; 
                     border-radius: 18px; padding: 10px 15px; max-width: 80%;'>
                    {message}
                </div>
                <div style='color: #AAA; font-size: 12px; margin-top: 5px;'>System</div>
            </div>
            """
        
        # Add formatted message to display
        self.chat_display.append(formatted_message)
        
        # Scroll to bottom
        self.chat_display.ensureCursorVisible()
    
    def update_tool_status(self, status_data):
        # Update the tools button text
        connected_tools = len(status_data)
        self.tools_button.setText(f"{connected_tools} MCP tools available")
        
        # Update the tools menu
        tools_menu = self.tools_button.menu()
        tools_menu.clear()
        
        for name, status in status_data:
            tool_action = QAction(f"{name} ({status})", self)
            tools_menu.addAction(tool_action)

# Main application entry point
def main():
    app = QApplication(sys.argv)
    window = ChatbotWindow()
    window.show()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
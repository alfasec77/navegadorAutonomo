import sys
import asyncio
import threading
import time
from datetime import datetime
import random
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                            QLabel, QTextEdit, QPushButton, QHBoxLayout, 
                            QSystemTrayIcon, QMenu, QPlainTextEdit, QSplitter,
                            QComboBox, QProgressBar, QToolButton, QSizePolicy,
                            QMessageBox)
from PyQt6.QtCore import pyqtSignal, QObject, Qt, QTimer, QPropertyAnimation, QEasingCurve, QRect, QSize
from PyQt6.QtGui import QIcon, QAction, QFont, QColor, QKeySequence, QPixmap, QShortcut
from langchain_openai import ChatOpenAI
from browser_use import Agent
from dotenv import load_dotenv
import os

# Load environment variables
load_dotenv()

class WorkerSignals(QObject):
    """
    Defines the signals available from the worker thread.
    """
    finished = pyqtSignal()
    error = pyqtSignal(str)
    log = pyqtSignal(str)
    progress = pyqtSignal(int)

class AgentWorker(threading.Thread):
    """
    Worker thread for running the browser-use agent.
    """
    def __init__(self, task):
        super().__init__()
        self.task = task
        self.signals = WorkerSignals()
        self.running = True
        self.loop = None
        self.agent = None
        self.progress_timer = None
        
    def run(self):
        """
        Initialize the event loop in this thread and run the agent.
        """
        try:
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            
            # Start progress updates
            self.start_progress_updates()
            self.loop.run_until_complete(self.run_agent())
            self.signals.finished.emit()
        except Exception as e:
            self.signals.error.emit(str(e))
        finally:
            if self.loop:
                self.loop.close()
            if self.progress_timer:
                self.progress_timer.cancel()
    
    async def run_agent(self):
        """
        Create and run the browser-use agent.
        """
        self.log_message("Initializing browser-use agent...")
        self.agent = Agent(
            task=self.task,
            llm=ChatOpenAI(model="gpt-4o"),
        )
        
        self.log_message("🚀 Agent initialized successfully!")
        
        self.log_message(f"Starting agent with task: {self.task}")
        
        # Run the agent as long as the thread is marked as running
        if self.running:
            await self.agent.run()
            
        self.log_message("Agent execution completed.")
        self.agent = None
    
    def stop(self):
        """
        Stop the agent execution.
        """
        self.running = False
        if self.loop:
            self.log_message("🛑 Stopping agent...")
            # Create a task to stop the loop
            asyncio.run_coroutine_threadsafe(self.stop_loop(), self.loop)
    
    async def stop_loop(self):
        """
        Stop the event loop.
        """
        # This will be run in the event loop to stop it
        for task in asyncio.all_tasks(self.loop):
            if task is not asyncio.current_task():
                task.cancel()
    
    def log_message(self, message):
        """
        Send a log message to the GUI.
        """
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.signals.log.emit(f"[{timestamp}] {message}")
    
    def start_progress_updates(self):
        """
        Start sending periodic progress updates.
        """
        self.progress_value = 0
        self.progress_timer = threading.Timer(0.5, self.update_progress)
        self.progress_timer.daemon = True
        self.progress_timer.start()
    
    def update_progress(self):
        """
        Update the progress bar with a simulated progress value.
        """
        if self.running:
            self.progress_value = min(99, self.progress_value + random.randint(1, 5))
            self.signals.progress.emit(self.progress_value)
            self.progress_timer = threading.Timer(0.5, self.update_progress)
            self.progress_timer.daemon = True
            self.progress_timer.start()


class BrowserUseGUI(QMainWindow):
    """
    Main GUI window for the browser-use application.
    """
    def __init__(self):
        super().__init__()
        self.agent_worker = None
        self.tray_icon = None
        self.task_history = []
        self.images = self.load_images()
        self.animation = None
        self.theme_colors = self.get_theme_colors()
        self.setup_shortcuts()
        self.init_ui()
        self.setup_tray_icon()  # Move this after init_ui to ensure window is properly set up first
    
    def load_images(self):
        """
        Load images from Cloudinary URLs.
        """
        images = {}
        
        # Load go button image
        go_button_url = "https://res.cloudinary.com/drrvnflqy/image/upload/v1741837162/go-button_tetnk1.png"
        go_button_pixmap = QPixmap()
        go_button_pixmap.loadFromData(self.download_image(go_button_url))
        images['go_button'] = go_button_pixmap
        
        # Load stop button image
        stop_button_url = "https://res.cloudinary.com/drrvnflqy/image/upload/v1741837164/stop-button_yyiw2m.png"
        stop_button_pixmap = QPixmap()
        stop_button_pixmap.loadFromData(self.download_image(stop_button_url))
        images['stop_button'] = stop_button_pixmap
        
        # Load agent running status image
        agent_running_url = "https://res.cloudinary.com/drrvnflqy/image/upload/v1741837161/agent-running_zzt6xc.png"
        agent_running_pixmap = QPixmap()
        agent_running_pixmap.loadFromData(self.download_image(agent_running_url))
        images['agent_running'] = agent_running_pixmap
        
        # Load agent ready status image
        agent_ready_url = "https://res.cloudinary.com/drrvnflqy/image/upload/v1741837160/ready-state_kdxegs.png"
        agent_ready_pixmap = QPixmap()
        agent_ready_pixmap.loadFromData(self.download_image(agent_ready_url))
        images['agent_ready'] = agent_ready_pixmap
        
        return images
    
    def download_image(self, url):
        """
        Download image data from URL.
        """
        import requests
        try:
            response = requests.get(url)
            return response.content
        except Exception as e:
            print(f"Error downloading image: {e}")
            return None
        
    def init_ui(self):
        """
        Initialize the user interface.
        """
        self.setWindowTitle('Browser Use GUI')
        self.setGeometry(300, 300, 900, 700)
        self.setMinimumSize(1000, 800)  # Increased minimum window size
        
        # Set application style
        self.setStyleSheet(f"""
            QMainWindow, QWidget {{ background-color: {self.theme_colors['background']}; }}
            QLabel {{ color: {self.theme_colors['text']}; }}
            QTextEdit, QPlainTextEdit {{ 
                background-color: {self.theme_colors['input_bg']}; 
                color: {self.theme_colors['text']}; 
                border-radius: 8px; 
                border: 1px solid {self.theme_colors['border']}; 
                padding: 8px; 
            }}
        """)
        
        # Create central widget and layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        
        # Create a splitter to divide the UI into top and bottom sections
        splitter = QSplitter(Qt.Orientation.Vertical)
        main_layout.addWidget(splitter)
        splitter.setSizes([600, 200])  # Allocate more space to the top section
        
        # Top section for task input and controls
        top_widget = QWidget()
        top_layout = QVBoxLayout(top_widget)
        
        # Task description section
        task_label = QLabel('Enter Task Description:')
        task_label.setFont(QFont('Arial', 14, QFont.Weight.Bold))
        top_layout.addWidget(task_label)
        
        # Task input with history
        task_input_layout = QHBoxLayout()
        
        # Task input area
        self.task_input = QTextEdit()
        self.task_input.setPlaceholderText('Describe what you want the browser agent to do...')
        self.task_input.setMinimumHeight(120)
        self.task_input.setStyleSheet(f"""
            border: 2px solid {self.theme_colors['border']};
            border-radius: 10px;
            padding: 10px;
            font-size: 16pt;
            color: white;
            font-weight: bold;
            background-color: #1E293B;
        """)
        task_input_layout.addWidget(self.task_input, 5)  # Increased proportion
        
        # Task history dropdown
        history_layout = QVBoxLayout()
        history_label = QLabel("History:")
        history_label.setFont(QFont('Arial', 10))
        history_layout.addWidget(history_label)
        
        self.history_combo = QComboBox()
        self.history_combo.setMinimumWidth(150)
        self.history_combo.setStyleSheet(f"""
            background-color: {self.theme_colors['input_bg']};
            border: 1px solid {self.theme_colors['border']};
            border-radius: 5px;
            padding: 5px;
            min-height: 30px;
        """)
        self.history_combo.currentTextChanged.connect(self.load_task_from_history)
        history_layout.addWidget(self.history_combo)
        
        task_input_layout.addLayout(history_layout, 1)  # Maintained proportion
        top_layout.addLayout(task_input_layout)
        
        # Buttons layout
        button_layout = QHBoxLayout()
        
        # Start button with image
        self.start_button = QPushButton()
        if 'go_button' in self.images:
            icon = QIcon(self.images['go_button'])
            self.start_button.setIcon(icon)
            self.start_button.setIconSize(QSize(350, 150))  # Further increased size
            self.start_button.setFixedSize(400, 170)  # Larger fixed button size
        else:
            self.start_button.setText('🚀 START AGENT')
            
        self.start_button.setMinimumHeight(60)
        self.start_button.setFont(QFont('Arial', 12, QFont.Weight.Bold))
        self.start_button.setStyleSheet(f"""
            background-color: {self.theme_colors['start_button']};
            color: white;
            border-radius: 10px;
            padding: 10px;
            border: none;
        """)
        self.start_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_button.clicked.connect(self.start_agent)
        button_layout.addWidget(self.start_button)
        
        # Stop button with image
        self.stop_button = QPushButton()
        if 'stop_button' in self.images:
            # Use the image directly as a background instead of an icon
            self.stop_button.setStyleSheet(f"""
                QPushButton {{
                    background-color: #8B0000;
                    border: 3px solid #FF0000;
                    border-radius: 10px;
                    padding: 0px;
                    margin: 5px;
                }}
                QPushButton:pressed {{
                    background-color: #FF0000;
                }}
            """)
            # Create a label with the larger image and add it to the button's layout
            stop_layout = QHBoxLayout(self.stop_button)
            stop_layout.setContentsMargins(0, 0, 0, 0)
            stop_image_label = QLabel()
            stop_image_label.setPixmap(self.images['stop_button'].scaled(
                350, 150, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            ))
            stop_image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            stop_layout.addWidget(stop_image_label)
            self.stop_button.setFixedSize(400, 170)  # Larger fixed button size
        else:
            self.stop_button.setText('🛑 EMERGENCY STOP')
            
        self.stop_button.setMinimumWidth(250)
        self.stop_button.setFont(QFont('Arial', 14, QFont.Weight.ExtraBold))
        self.stop_button.setStyleSheet(f"""
            background-color: #8B0000;
            color: white;
            border-radius: 10px;
            padding: 10px;
            border: 3px solid #FF0000;
            margin: 5px;
        """)
        self.stop_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_button.clicked.connect(self.stop_agent)
        self.stop_button.setEnabled(False)
        button_layout.addWidget(self.stop_button)
        
        top_layout.addLayout(button_layout)
        
        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setStyleSheet(f"""
            QProgressBar {{
                border: 2px solid {self.theme_colors['border']};
                border-radius: 5px;
                text-align: center;
                height: 25px;
            }}
            QProgressBar::chunk {{
                background-color: {self.theme_colors['progress']};
                width: 10px;
                margin: 0.5px;
            }}
        """)
        top_layout.addWidget(self.progress_bar)
        
        # Status label with prominent styling
        self.status_label = QLabel()
        self.status_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        # Set the initial ready state image
        if 'agent_ready' in self.images:
            pixmap = self.images['agent_ready']
            self.status_label.setPixmap(pixmap.scaled(800, 200, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            self.status_label.setStyleSheet("background-color: rgba(52, 73, 94, 0.3); border-radius: 15px; padding: 10px;")
        else:
            self.status_label.setText('Ready')
            self.status_label.setFont(QFont('Arial', 16, QFont.Weight.Bold))
            self.status_label.setStyleSheet(f"padding: 15px; border: 2px solid {self.theme_colors['border']}; border-radius: 10px; background-color: {self.theme_colors['status_bg']};")
        
        self.status_label.setMinimumHeight(220)  # Increased minimum height
        self.status_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        top_layout.addWidget(self.status_label)
        
        splitter.addWidget(top_widget)
        
        # Bottom section for log display
        self.log_display = QPlainTextEdit()
        self.log_display.setReadOnly(True)
        # Create a "Matrix" style monospace font
        matrix_font = QFont('Courier New', 12)
        matrix_font.setBold(True)
        self.log_display.setFont(matrix_font)
        self.log_display.setStyleSheet(f"""
            background-color: #000000;
            color: #00FF00;
            border-radius: 10px;
            padding: 10px;
            border: 1px solid #00FF00;
        """)
        self.log_display.setPlaceholderText("> Agent activity log will appear here...")
        splitter.addWidget(self.log_display)
    
    def start_agent(self):
        """
        Start the browser-use agent with the provided task.
        """
        # First check if agent is already running and stop it if needed
        if self.agent_worker and self.agent_worker.is_alive():
            self.stop_agent()
            # Wait a moment for the agent to properly stop
            QTimer.singleShot(500, lambda: self._start_agent_impl())
        else:
            self._start_agent_impl()
    
    def _start_agent_impl(self):
        """
        Implementation of starting the agent after ensuring previous agent is stopped
        """
        task = self.task_input.toPlainText().strip()
        if not task:
            self.status_label.setText('Error: Please enter a task description')
            return
        
        # Add task to history if not already there
        if task not in self.task_history:
            self.task_history.append(task)
            self.history_combo.addItem(task[:30] + "..." if len(task) > 30 else task)
        
        # Disable start button and enable stop button
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        
        # Animate the status label
        self.animate_status_label()
        
        # Update status with running image
        if 'agent_running' in self.images:
            pixmap = self.images['agent_running']
            self.status_label.setPixmap(pixmap.scaled(800, 200, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            self.status_label.setStyleSheet("background-color: rgba(255, 160, 0, 0.3); border-radius: 15px; padding: 10px;")
        else:
            self.status_label.setText('🤖 AGENT IS RUNNING')
            self.status_label.setStyleSheet(f"""
                padding: 15px; 
                border: 2px solid #FFC107; 
                border-radius: 10px; 
                background-color: #FFA000; 
                color: white;
                font-weight: bold;
            """)
        
        self.log_display.clear()
        self.progress_bar.setValue(0)
        self.log_message("✨ Starting new agent session...")
        
        # Create and start worker thread
        self.agent_worker = AgentWorker(task)
        self.agent_worker.signals.finished.connect(self.on_agent_finished)
        self.agent_worker.signals.error.connect(self.on_agent_error)
        self.agent_worker.signals.progress.connect(self.update_progress)
        self.agent_worker.signals.log.connect(self.log_message)
        self.agent_worker.start()
    
    def stop_agent(self):
        """
        Stop the running agent.
        """
        if self.agent_worker and self.agent_worker.is_alive():
            # Update status label to show stopping state
            if hasattr(self, 'images') and 'agent_ready' in self.images:
                # We could create a specific "stopping" image, but for now reuse the ready image with a red tint
                pixmap = self.images['agent_ready']
                self.status_label.setPixmap(pixmap.scaled(800, 200, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                self.status_label.setStyleSheet("background-color: rgba(139, 0, 0, 0.5); border-radius: 15px; padding: 10px;")
            else:
                self.status_label.setText('🛑 STOPPING AGENT...')
                self.status_label.setStyleSheet(f"""
                    padding: 15px; 
                    border: 2px solid #FF0000; 
                    border-radius: 10px; 
                    background-color: #8B0000; 
                    color: white;
                """)
            self.agent_worker.stop()
            
            # Wait for the thread to finish with a timeout
            start_time = time.time()
            while self.agent_worker.is_alive() and time.time() - start_time < 5:  # 5 second timeout
                time.sleep(0.1)
                QApplication.processEvents()  # Keep UI responsive
                
            # If thread is still alive after timeout, we'll just proceed and let it terminate in background
            if self.agent_worker.is_alive():
                self.log_message("⚠️ Agent stop timeout - proceeding anyway")
    
    def on_agent_finished(self):
        """
        Handle agent completion.
        """
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        
        # Update status with ready image
        if 'agent_ready' in self.images:
            pixmap = self.images['agent_ready']
            self.status_label.setPixmap(pixmap.scaled(800, 200, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            self.status_label.setStyleSheet("background-color: rgba(39, 174, 96, 0.3); border-radius: 15px; padding: 10px;")  # Light green tint
        else:
            self.status_label.setText('✅ Agent Finished Successfully')
            self.status_label.setStyleSheet(f"""
                padding: 15px; 
                border: 2px solid {self.theme_colors['border']}; 
                border-radius: 10px; 
                background-color: {self.theme_colors['success_bg']}; 
                color: white;
            """)
            
        self.progress_bar.setValue(100)
        self.log_message("✅ Agent session completed successfully.")
    
    def on_agent_error(self, error_msg):
        """
        Handle agent errors.
        """
        self.log_message(f"ERROR: {error_msg}")
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        
        # Update status with error indication
        if 'agent_ready' in self.images:
            pixmap = self.images['agent_ready']
            self.status_label.setPixmap(pixmap.scaled(800, 200, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            self.status_label.setStyleSheet("background-color: rgba(183, 28, 28, 0.5); border-radius: 15px; padding: 10px;")  # Red tint
        else:
            self.status_label.setText('❌ Agent Error')
            self.status_label.setStyleSheet(f"""
                padding: 15px; 
                border: 2px solid #FF0000; 
                border-radius: 10px; 
                background-color: #B71C1C; 
                color: white;
            """)
    
    def log_message(self, message):
        """
        Add a message to the log display.
        """
        # Format the message with a Matrix-style prefix
        formatted_message = f"> {message}"
        self.log_display.appendPlainText(formatted_message)
        # Auto-scroll to the bottom
        self.log_display.verticalScrollBar().setValue(
            self.log_display.verticalScrollBar().maximum()
        )
    
    def update_progress(self, value):
        """
        Update the progress bar.
        """
        self.progress_bar.setValue(value)
    
    def load_task_from_history(self, task_preview):
        """
        Load a task from history into the task input field.
        """
        if not task_preview:
            return
            
        # Find the full task from the preview
        for task in self.task_history:
            preview = task[:30] + "..." if len(task) > 30 else task
            if preview == task_preview:
                self.task_input.setText(task)
                break
    
    def animate_status_label(self):
        """
        Animate the status label to draw attention.
        """
        if self.animation:
            self.animation.stop()
            
        self.animation = QPropertyAnimation(self.status_label, b"geometry")
        self.animation.setDuration(300)
        self.animation.setStartValue(self.status_label.geometry())
        
        # Create a slightly larger geometry for the animation
        geo = self.status_label.geometry()
        larger_geo = QRect(geo.x() - 10, geo.y() - 5, geo.width() + 20, geo.height() + 10)
        self.animation.setEndValue(larger_geo)
        self.animation.setEasingCurve(QEasingCurve.Type.OutBack)
        self.animation.start()
    
    def setup_tray_icon(self):
        """
        Set up the system tray icon and menu.
        """
        # First check if system tray is available
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.log_message("⚠️ System tray is not available on this system")
            QMessageBox.warning(self, "System Tray Unavailable", 
                               "The system tray is not available on your system.\n"
                               "The application will not minimize to tray.")
            return
            
        # Create a proper icon for the tray
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.png")
        
        # If the icon file doesn't exist, create a fallback icon
        if not os.path.exists(icon_path):
            # Use the agent_ready image if available, otherwise create a blank icon
            if 'agent_ready' in self.images:
                self.images['agent_ready'].save(icon_path)
            else:
                # Create a simple colored square as fallback icon
                fallback_icon = QPixmap(64, 64)
                fallback_icon.fill(QColor(self.theme_colors['start_button']))
                fallback_icon.save(icon_path)
        
        # Create the tray icon with the icon
        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setIcon(QIcon(icon_path))
        self.tray_icon.setToolTip("Browser Use Agent")
        
        # Create the tray menu
        tray_menu = QMenu()
        
        # Add actions to the menu
        show_action = QAction("Show GUI", self)
        show_action.triggered.connect(self.show_and_raise)
        
        stop_action = QAction("Stop Agent", self)
        stop_action.triggered.connect(self.stop_agent)
        
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self.close_application)
        
        tray_menu.addAction(show_action)
        tray_menu.addAction(stop_action)
        tray_menu.addSeparator()
        tray_menu.addAction(quit_action)
        
        self.tray_icon.setContextMenu(tray_menu)
        
        # Try to show the tray icon
        self.tray_icon.show()
        
        # Connect the tray icon activation signal
        self.tray_icon.activated.connect(self.tray_icon_activated)
        
        # KDE specific: Check if the tray icon is actually visible after a short delay
        QTimer.singleShot(1000, self.verify_tray_icon)
    
    def verify_tray_icon(self):
        """
        Verify that the tray icon is actually visible and working.
        Some desktop environments (especially KDE) may report isSystemTrayAvailable
        as True but still not show the icon.
        """
        if self.tray_icon and not self.tray_icon.isVisible():
            self.log_message("⚠️ System tray icon may not be visible on KDE")
            # Try an alternative approach for KDE
            self.tray_icon.hide()
            # Create a new tray icon with a different approach
            self.tray_icon = QSystemTrayIcon(QIcon(os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.png")), self)
            self.tray_icon.setContextMenu(self.tray_icon.contextMenu())
            self.tray_icon.activated.connect(self.tray_icon_activated)
            self.tray_icon.show()
            
            # If still not visible, inform the user
            QTimer.singleShot(1000, self.final_tray_check)
    
    def final_tray_check(self):
        """
        Final check for tray icon visibility.
        """
        if self.tray_icon and not self.tray_icon.isVisible():
            self.log_message("⚠️ Could not create system tray icon")
            QMessageBox.information(self, "System Tray Issue", 
                                   "The system tray icon could not be created.\n"
                                   "This is a known issue with some KDE configurations.\n\n"
                                   "The application will still run normally, but will not\n"
                                   "minimize to the system tray.")
    
    def show_and_raise(self):
        """
        Show, raise and activate the window.
        """
        self.show()
        self.raise_()
        self.activateWindow()
    
    def tray_icon_activated(self, reason):
        """
        Handle tray icon activation.
        """
        # For KDE, we need to handle both DoubleClick and Trigger
        if reason in [QSystemTrayIcon.ActivationReason.Trigger, 
                      QSystemTrayIcon.ActivationReason.DoubleClick]:
            self.show_and_raise()
    
    def setup_shortcuts(self):
        """
        Set up keyboard shortcuts.
        """
        # Start agent with Ctrl+Return
        start_shortcut = QShortcut(QKeySequence("Ctrl+Return"), self)
        start_shortcut.activated.connect(self.start_agent)
        
        # Stop agent with Esc
        stop_shortcut = QShortcut(QKeySequence("Esc"), self)
        stop_shortcut.activated.connect(self.stop_agent)
    
    def get_theme_colors(self):
        """
        Get the theme colors.
        """
        return {
            'background': '#2C3E50',
            'input_bg': '#34495E',
            'text': '#ECF0F1',
            'border': '#3498DB',
            'start_button': '#27AE60',
            'stop_button': '#8B0000',
            'status_bg': '#34495E',
            'success_bg': '#27AE60',
            'error_bg': '#C0392B',
            'progress': '#3498DB'
        }
    
    def close_application(self):
        """
        Properly close the application.
        """
        self.stop_agent()  # Make sure to stop the agent if it's running
        QApplication.quit()

    def closeEvent(self, event):
        """
        Handle the window close event.
        """
        if self.agent_worker and self.agent_worker.is_alive():
            # If tray icon is available, minimize to tray
            if self.tray_icon and self.tray_icon.isVisible():
                self.hide()
                self.tray_icon.showMessage(
                    "Browser Use Agent", 
                    "The agent is still running. The application will continue in the system tray.",
                    QSystemTrayIcon.MessageIcon.Information,
                    3000
                )
                event.ignore()
            else:
                # No tray icon, ask user what to do
                reply = QMessageBox.question(
                    self, 'Exit Confirmation',
                    'The agent is still running. Do you want to stop it and exit?',
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No
                )
                
                if reply == QMessageBox.StandardButton.Yes:
                    self.stop_agent()
                    # Give the agent a moment to stop
                    QTimer.singleShot(500, lambda: QApplication.quit())
                    event.accept()
                else:
                    event.ignore()
        else:
            # Clean up the tray icon if it exists
            if self.tray_icon:
                self.tray_icon.hide()
            event.accept()

def main():
    app = QApplication(sys.argv)
    
    # Set application icon
    app_icon = QIcon()
    icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.png")
    if os.path.exists(icon_path):
        app_icon = QIcon(icon_path)
        app.setWindowIcon(app_icon)
    else:
        # Create a default icon if none exists
        default_icon = QPixmap(64, 64)
        default_icon.fill(QColor("#27AE60"))  # Green color
        app_icon = QIcon(default_icon)
        app.setWindowIcon(app_icon)
        
        # Save the icon for future use
        default_icon.save(icon_path)
    
    # Create and show the main window
    window = BrowserUseGUI()
    window.show()
    
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
    
    # Prevent the script from exiting until all threads are done
    # This ensures the application doesn't close while the agent is running
    for thread in threading.enumerate():
        if thread is not threading.current_thread():
            thread.join()
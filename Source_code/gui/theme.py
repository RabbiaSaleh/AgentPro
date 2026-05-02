from PyQt5.QtGui import QPalette, QColor
from PyQt5.QtCore import Qt

class ThemeManager:
    """Manage light and dark themes for the application"""
    
    @staticmethod
    def get_light_theme():
        """Return light theme stylesheet"""
        return """
            QMainWindow {
                background-color: #f5f5f5;
            }
            QWidget {
                background-color: #ffffff;
                color: #2c3e50;
                font-family: 'Segoe UI', Arial, sans-serif;
                font-size: 10pt;
            }
            QPushButton {
                background-color: #3498db;
                color: white;
                border: none;
                padding: 12px 24px;
                border-radius: 6px;
                font-weight: bold;
                font-size: 11pt;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
            QPushButton:pressed {
                background-color: #21618c;
            }
            QPushButton:disabled {
                background-color: #bdc3c7;
            }
            QLabel {
                color: #2c3e50;
                background-color: transparent;
            }
            QTableWidget {
                background-color: #ffffff;
                border: 1px solid #dcdde1;
                border-radius: 4px;
                gridline-color: #ecf0f1;
            }
            QTableWidget::item {
                padding: 8px;
            }
            QHeaderView::section {
                background-color: #34495e;
                color: white;
                padding: 8px;
                border: none;
                font-weight: bold;
            }
            QProgressBar {
                border: 2px solid #bdc3c7;
                border-radius: 6px;
                text-align: center;
                background-color: #ecf0f1;
            }
            QProgressBar::chunk {
                background-color: #3498db;
                border-radius: 4px;
            }
            QTextEdit {
                background-color: #ffffff;
                border: 1px solid #dcdde1;
                border-radius: 4px;
                padding: 8px;
            }
            QScrollBar:vertical {
                border: none;
                background-color: #ecf0f1;
                width: 12px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical {
                background-color: #95a5a6;
                border-radius: 6px;
                min-height: 20px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #7f8c8d;
            }
        """
    
    @staticmethod
    def get_dark_theme():
        """Return dark theme stylesheet"""
        return """
            QMainWindow {
                background-color: #1e1e1e;
            }
            QWidget {
                background-color: #2d2d2d;
                color: #e0e0e0;
                font-family: 'Segoe UI', Arial, sans-serif;
                font-size: 10pt;
            }
            QPushButton {
                background-color: #0d7377;
                color: white;
                border: none;
                padding: 12px 24px;
                border-radius: 6px;
                font-weight: bold;
                font-size: 11pt;
            }
            QPushButton:hover {
                background-color: #14FFEC;
                color: #0d7377;
            }
            QPushButton:pressed {
                background-color: #0a5a5d;
            }
            QPushButton:disabled {
                background-color: #4a4a4a;
            }
            QLabel {
                color: #e0e0e0;
                background-color: transparent;
            }
            QTableWidget {
                background-color: #3a3a3a;
                border: 1px solid #555555;
                border-radius: 4px;
                gridline-color: #555555;
                color: #e0e0e0;
            }
            QTableWidget::item {
                padding: 8px;
            }
            QHeaderView::section {
                background-color: #0d7377;
                color: white;
                padding: 8px;
                border: none;
                font-weight: bold;
            }
            QProgressBar {
                border: 2px solid #555555;
                border-radius: 6px;
                text-align: center;
                background-color: #3a3a3a;
                color: #e0e0e0;
            }
            QProgressBar::chunk {
                background-color: #14FFEC;
                border-radius: 4px;
            }
            QTextEdit {
                background-color: #3a3a3a;
                border: 1px solid #555555;
                border-radius: 4px;
                padding: 8px;
                color: #e0e0e0;
            }
            QScrollBar:vertical {
                border: none;
                background-color: #3a3a3a;
                width: 12px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical {
                background-color: #666666;
                border-radius: 6px;
                min-height: 20px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #0d7377;
            }
        """
    
    @staticmethod
    def apply_theme(app, theme_name="light"):
        """Apply theme to application"""
        if theme_name == "dark":
            app.setStyleSheet(ThemeManager.get_dark_theme())
        else:
            app.setStyleSheet(ThemeManager.get_light_theme())

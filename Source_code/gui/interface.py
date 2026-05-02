# interface.py 

import os
import matplotlib
from matplotlib.font_manager import stretch_dict

matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns
import pandas as pd
from PyQt5.QtWidgets import *
from PyQt5.QtCore import QThread, pyqtSignal, Qt
from PyQt5.QtGui import QPixmap, QIcon
from core.loader import FileLoader
from core.analyzer import DataAnalyzer
from core.anomalies import AnomalyDetector
from core.correlations import CorrelationAnalyzer
from core.cleaner import DataCleaner
from core.nlq import NLQProcessor, get_fast_model
from core.what_if import WhatIfAnalyzer
from export.exporter import Exporter
from utils.helpers import ensure_dir
from utils.logger import Logger
import ollama
from PyQt5.QtWidgets import (
    QTabWidget, QFormLayout, QComboBox, QLineEdit, QHBoxLayout,
    QProgressBar, QLabel, QTableWidget, QTableWidgetItem, QHeaderView
)
from PyQt5.QtCore import QSettings
import socket, subprocess, os, time
from PyQt5.QtCore import QTimer
import subprocess
import json
import threading
import socket
import time
import re
import shutil
from PyQt5.QtCore import QThread, pyqtSignal
import os, math, datetime, mimetypes
from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QScrollArea, QWidget, QGridLayout,
    QFileDialog, QMessageBox, QFrame)
from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QPixmap, QIcon
from utils.i18n import tr, set_language
from core.nlq import get_fast_model, is_ollama_running




class DownloadWorker(QThread):
    progress = pyqtSignal(str)
    finished = pyqtSignal(bool, str)  # success, message

    def __init__(self, tag):
        super().__init__()
        self.tag = tag

    def run(self):
        try:
            # Stream output so UI can show logs
            p = subprocess.Popen(
                ["ollama", "pull", self.tag],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1
            )
            if p.stdout is None:
                self.finished.emit(False, "No output from ollama")
                return
            for line in p.stdout:
                self.progress.emit(line.strip())
            ret = p.wait()
            if ret == 0:
                self.finished.emit(True, f"Model {self.tag} downloaded")
            else:
                self.finished.emit(False, f"ollama returned exit code {ret}")
        except FileNotFoundError:
            self.finished.emit(False, "Ollama CLI not found")
        except Exception as e:
            self.finished.emit(False, str(e))
        
        # After: self.finished.emit(True, f"Model {self.tag} downloaded")
        self.finished.emit(True, f"Model {self.tag} downloaded")

        # Add this → refreshes the tab
        QTimer.singleShot(1000, self.parent().setup_download_tab)  # Refresh UI


class InstantWorker(QThread):
    finished = pyqtSignal(dict)

    def __init__(self, path):
        super().__init__()
        self.path = path
        self.logger = Logger()

    def _check_ollama_running(self, timeout=5):
        """Check if Ollama service is actually responding."""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            result = sock.connect_ex(('127.0.0.1', 11434))
            sock.close()
            return result == 0
        except Exception as e:
            self.logger.warning(f"Ollama check failed: {e}")
            return False

    def _wait_for_ollama(self, max_wait=15):
        """Wait up to max_wait seconds for Ollama to be ready."""
        start = time.time()
        while time.time() - start < max_wait:
            if self._check_ollama_running():
                self.logger.info("Ollama is responding [OK]")
                return True
            self.logger.info(f"Waiting for Ollama... ({int(time.time() - start)}s)")
            time.sleep(1)
        self.logger.warning(f"Ollama not responding after {max_wait}s")
        return False

    def _sample_df(self, df, max_rows=500):
        """Return small random sample (deterministic) for fast analysis."""
        try:
            n = min(len(df), max_rows)
            if n == len(df):
                return df.copy()
            return df.sample(n=n, random_state=1)
        except Exception:
            return df.head(max_rows).copy()

    def run(self):
        self.logger.info("Starting instant analysis...")
        import shutil, os
        from utils.helpers import ensure_dir
        # 1. always start with empty graph folder → user sees only latest
        shutil.rmtree(ensure_dir("output/graphs"), ignore_errors=True)

        df_full = FileLoader().load_file(self.path)          # complete frame for UI/export

        # 2. small sample for heavy AI (invisible to user)
        SAMPLE_SIZE = 50_000
        df_sample = (df_full.sample(n=SAMPLE_SIZE, random_state=42)
                    if len(df_full) > SAMPLE_SIZE else df_full)

        # 3. run all analytics on SAMPLE only
        analyzer        = DataAnalyzer(df_sample)
        core_results    = analyzer.analyze()
        anomaly_data    = AnomalyDetector(df_sample).detect()
        corr_results    = CorrelationAnalyzer(df_sample).analyze()
        correlation_pairs = corr_results.get('top_pairs', [])

        # 4. quick local suggestions (same logic as before)
        local_suggestions = []
        if core_results.get('duplicates', {}).get('total_duplicates', 0) > 0:
            local_suggestions.append("Drop or review duplicate rows (possible bad imports).")
        if core_results.get('missing_data'):
            cols_missing = [c for c, v in core_results['missing_data'].items() if v.get('count', 0) > 0]
            if cols_missing:
                local_suggestions.append(f"Impute or review missing values in: {', '.join(cols_missing[:5])}.")
        numeric_cols = df_sample.select_dtypes(include='number').columns.tolist()
        if numeric_cols and len(numeric_cols) >= 2 and correlation_pairs:
            top = [f"{p['col1']} & {p['col2']} (corr={p['corr']:+.2f})" for p in correlation_pairs[:3]]
            local_suggestions.append("Investigate top correlations: " + "; ".join(top))
        if not local_suggestions:
            local_suggestions.append("Run summary statistics and inspect top/bottom records for anomalies.")

        # 5. build short summary (same as before)
        stats        = core_results.get('statistics', {})
        missing_total = sum(v['count'] for v in core_results.get('missing_data', {}).values()) if core_results.get('missing_data') else 0
        lines = [
            f"Dataset (sampled): {len(df_sample):,} rows × {len(df_sample.columns)} columns",
            f"Full dataset: {len(df_full):,} rows × {len(df_full.columns)} columns",
            f"Duplicates (sample): {core_results.get('duplicates', {}).get('total_duplicates', 0)}",
            f"Missing values (sample): {missing_total}", ""
        ]
        if stats:
            for col in list(stats.keys())[:4]:
                s = stats[col]
                lines.append(f"{col}: mean={s.get('mean', 0):.2f}, range {s.get('min', '?')} → {s.get('max', '?')}")
        summary_text     = "\n".join(lines)
        local_sugg_text  = "\n".join(f"- {s}" for s in local_suggestions)

        # 6. anomaly table (same as before)
        anomaly_html     = "<i>No anomalies detected in sample.</i>"
        anomaly_csv_path = ""
        try:
            if anomaly_data:
                rows = [{'column': col, 'outliers_count': info.get('count', 0),
                        'outliers_pct': f"{info.get('percentage', 0):.1f}%"}
                        for col, info in anomaly_data.items()]
                anom_df = pd.DataFrame(rows).sort_values('outliers_count', ascending=False)
                analysis_dir      = ensure_dir("output/analysis")
                anomaly_csv_path  = os.path.join(analysis_dir, "anomalies_sample.csv")
                anom_df.to_csv(anomaly_csv_path, index=False)
                anomaly_html = anom_df.to_html(index=False)
        except Exception as e:
            self.logger.warning(f"Anomaly table creation failed: {e}")

        # 7. charts (same logic, just ensure folder is empty)
        images = []
        try:
            numeric = df_sample.select_dtypes(include='number')
            if len(numeric.columns) > 1:
                plt.figure(figsize=(6, 4))
                sns.heatmap(numeric.corr(), annot=False, cmap='RdYlGn', center=0, linewidths=.25)
                plt.title("Correlation Matrix (sample)")
                heat_path = os.path.join(ensure_dir("output/graphs"), "correlation_heatmap_sample.png")
                plt.savefig(heat_path, dpi=100, bbox_inches='tight')
                plt.close(); images.append(heat_path)

            for col in numeric.columns[:3]:
                plt.figure(figsize=(5, 3))
                sns.histplot(df_sample[col].dropna(), kde=False, bins=20, color="#3b82f6")
                plt.title(f"Distribution: {col}")
                hist_path = os.path.join(ensure_dir("output/graphs"), f"dist_{col}.png")
                plt.savefig(hist_path, dpi=100, bbox_inches='tight')
                plt.close(); images.append(hist_path)

            # optional time-series plot (same as before)
            date_cols = [c for c in df_sample.columns
                        if 'date' in c.lower() or pd.api.types.is_datetime64_any_dtype(df_sample[c])]
            if date_cols:
                dt = date_cols[0]
                tmp = df_sample.copy()
                tmp[dt] = pd.to_datetime(tmp[dt], errors='coerce')
                if tmp[dt].notna().sum() > 1:
                    series_col = numeric.columns[0] if len(numeric) else None
                    if series_col:
                        ts = tmp.groupby(pd.Grouper(key=dt, freq='W'))[series_col].sum().dropna()
                        if len(ts) > 1:
                            plt.figure(figsize=(7, 3))
                            ts.plot()
                            plt.title(f"Time Series ({series_col} over {dt})")
                            ts_path = os.path.join(ensure_dir("output/graphs"), f"timeseries_{series_col}.png")
                            plt.savefig(ts_path, dpi=100, bbox_inches='tight')
                            plt.close(); images.append(ts_path)
        except Exception as e:
            self.logger.warning(f"Chart generation skipped: {e}")

        # 8. AI insights (same as before – uses sample)
        short_lines, short_text, ai_text = [], "", ""
        try:
            ollama_ready = self._wait_for_ollama(max_wait=6)
            if ollama_ready:
                fast_model = get_fast_model()
                prompt = f"""
    You are a senior business analyst. Based on the dataset summary and quick suggested actions, produce a short report containing FOUR sections:

    1) Summary (2-3 brief sentences describing the dataset and key metrics)
    2) Top Issues & Quick Actions (4 short numbered bullets)
    3) Key Correlations & Hypotheses (2-4 bullets with column names + correlation strength)
    4) Recommended next analyses & charts (2-3 bullets)

    Dataset summary:
    {summary_text}

    Quick suggested actions:
    {local_sugg_text}

    Anomalies (sample):\n{anomaly_html}

    Output: Plain text with the four labeled sections. Keep each bullet concise.
    """
                response = ollama.chat(model=fast_model,
                                    messages=[{'role': 'user', 'content': prompt}],
                                    options={'temperature': 0.12, 'num_predict': 140})
                ai_text = response['message']['content'].strip()
                if not ai_text:
                    ai_text = "\n".join(local_suggestions)
            else:
                ai_text = "\n".join(local_suggestions)
        except Exception as e:
            self.logger.warning(f"AI expansion failed: {e}")
            ai_text = "\n".join(local_suggestions)

        # 9. build short bullets for GUI
        try:
            for ln in ai_text.splitlines():
                ln = ln.strip()
                if not ln or len(ln) < 10 or len(ln) > 200:
                    continue
                if ln[:2].strip().isdigit() or ln.startswith(("1)", "2)", "3)", "##", "**")):
                    ln = ln.lstrip("0123456789-.) ").strip()
                short_lines.append(ln)
                if len(short_lines) >= 6:
                    break
        except Exception:
            short_lines = []
        short_text = "\n".join(short_lines[:6]) if short_lines else "\n".join(local_suggestions[:6])

        # 10. SINGLE report / export names (no timestamp → overwritten each run)
        report = Exporter().generate_fast_report(df_full, images, ai_text)

        # 11. final package for GUI
        issues = core_results.get('cleaning_issues', {})
        final_results = {
            'df': df_full,               # complete frame for UI
            'ai_insights': short_text,   # concise bullets
            'ai_report_full': ai_text,   # full AI report
            'summary': summary_text,
            'local_suggestions': local_suggestions,
            'anomaly_csv': anomaly_csv_path,
            'anomaly_html': anomaly_html,
            'graphs': images,
            'report_path': report,
            'rows': len(df_full),
            'cols': len(df_full.columns),
            'sample_rows': len(df_sample),
            'detected_issues': issues
        }

        self.logger.info("Fast analysis complete!")
        self.finished.emit(final_results)

# --- NEW: generic background function worker ---
class FuncWorker(QThread):
    finished = pyqtSignal(object, object)  # result, error

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self.fn = fn
        self.args = args
        self.kwargs = kwargs or {}

    def run(self):
        try:
            res = self.fn(*self.args, **self.kwargs)
            self.finished.emit(res, None)
        except Exception as e:
            self.finished.emit(None, e)


class MainInterface(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(tr("window_title"))

        self.setWindowState(Qt.WindowMaximized)
        self.setMinimumSize(1200, 600)

        self.df = None
        self.cleaner = None
        self.graphs = []
        self.exporter = Exporter()
        self.sliders = {}
        self.dark_mode = False
        self.current_chart_pixmap = None
        self._workers = []
        # track background function workers (non-blocking tasks)
        self._bg_workers = []

        _start_ollama_if_needed()
        QTimer.singleShot(3000, _pull_mini_model)
        self.init_ui()
        self.apply_theme()

    def _create_button(self, text, callback=None, icon=None, tooltip=None, style=None):
        btn = QPushButton(text)
        # Global hover effect (removed unsupported 'transition' property)
        btn.setStyleSheet(style or """
            QPushButton {
                background-color: #3b82f6;
                color: white;
                padding: 10px 18px;
                border-radius: 8px;
                font-size: 15px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #2563eb;
                color: #e0e8f0;
                border: 1px solid #1e40af;
            }
            QPushButton:pressed {
                background-color: #1e40af;
            }
            QPushButton:disabled {
                background-color: #a5b4fc;
                color: #e0e8f0;
            }
        """)
        if icon:
            btn.setIcon(QIcon(icon))
        if tooltip:
            btn.setToolTip(tooltip)
        if callback:
            btn.clicked.connect(callback)
        btn.setCursor(Qt.PointingHandCursor)
        return btn

    def init_ui(self):
        # MAIN TABS
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane { border: 0; background: #f8fafc; }
            QTabBar::tab { padding: 12px 24px; font-size: 14px; border-radius: 8px; }
            QTabBar::tab:selected { background: #3b82f6; color: white; }
        """)

        # TAB 1: Data Analysis (your original UI)
        self.main_tab = QWidget()
        main_layout = QVBoxLayout(self.main_tab)
        main_layout.setContentsMargins(30, 30, 30, 30)
        main_layout.setSpacing(20)

        # Header
        header = QHBoxLayout()
        title = QLabel("Analytica")
        title.setStyleSheet("font-size: 48px; font-weight: bold; color: #1e40af;")
        header.addWidget(title)
        header.addStretch()
        self.theme_btn = self._create_button("Dark Mode", self.toggle_theme)
        header.addWidget(self.theme_btn)
        main_layout.addLayout(header)

        subtitle = QLabel("Your Instant AI-Powered Data Analyst")
        subtitle.setStyleSheet("font-size: 20px; color: #475569;")
        subtitle.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(subtitle)

        # Upload button
        upload_btn = self._create_button(
            tr("upload_btn"),
            lambda: self.upload_file(),
            tooltip="Upload a data file"
        )
        upload_btn.setFixedHeight(70)
        main_layout.addWidget(upload_btn, alignment=Qt.AlignCenter)

        # Main Split - use QSplitter for responsive resizing
        main_split = QSplitter(Qt.Horizontal)
        main_split.setChildrenCollapsible(False)
        main_split.setHandleWidth(8)

        # Left: Data + What-If (put in a widget for splitter)
        left_widget = QWidget()
        left_panel = QVBoxLayout(left_widget)
        left_panel.setContentsMargins(0, 0, 0, 0)
        left_panel.setSpacing(12)
        left_panel.addWidget(QLabel("<h3>Data Preview (Top 50 rows)</h3>"))
        self.table = QTableWidget()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.table.setMinimumHeight(260)  # ensure visible area
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.setWordWrap(False)
        # allow horizontal scroll when many columns
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        left_panel.addWidget(self.table)

        # What-If Box
        whatif_box = QGroupBox("What-If Scenario Simulator")
        whatif_layout = QVBoxLayout()
        whatif_layout.addWidget(QLabel("Adjust key metrics and see impact instantly:"))
        self.whatif_sliders_layout = QVBoxLayout()
        whatif_layout.addLayout(self.whatif_sliders_layout)
        self.whatif_btn = self._create_button(
            "Run Scenario",
            self.run_whatif,
            tooltip="Apply scenario changes"
        )
        whatif_layout.addWidget(self.whatif_btn, alignment=Qt.AlignCenter)
        self.whatif_result = QLabel("Results will appear here")
        self.whatif_result.setWordWrap(True)
        whatif_layout.addWidget(self.whatif_result)
        self.whatif_chart = QLabel()
        self.whatif_chart.setMinimumHeight(400)  # larger so chart won't be cropped
        self.whatif_chart.setAlignment(Qt.AlignCenter)
        self.whatif_chart.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.whatif_chart.setScaledContents(False)
        whatif_layout.addWidget(self.whatif_chart)
        whatif_box.setLayout(whatif_layout)
        left_panel.addWidget(whatif_box)
        main_split.addWidget(left_widget)
        main_split.setStretchFactor(0, 3)

        # RIGHT PANEL
        right_widget = QWidget()
        right_panel = QVBoxLayout(right_widget)
        right_panel.addWidget(QLabel("<h3>AI Business Insights</h3>"))
        self.result_box = QTextEdit()
        self.result_box.setReadOnly(True)
        right_panel.addWidget(self.result_box)

        chat_box = QGroupBox("Ask Anything in Plain English")
        chat_layout = QVBoxLayout()
        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText(tr("chat_placeholder"))
        ask_btn = self._create_button(
            "Ask Analytica Pro",
            self.ask_question,
            tooltip="Ask a question in plain English"
        )
        chat_layout.addWidget(self.chat_input)
        chat_layout.addWidget(ask_btn)
        chat_box.setLayout(chat_layout)
        right_panel.addWidget(chat_box)

        actions = QHBoxLayout()
        clean_btn = self._create_button("Clean Data", self.open_cleaning_dialog, tooltip="Open cleaning dialog")
        export_btn = self._create_button("Export Full Bundle", self.create_full_bundle, tooltip="Export all outputs")
        for btn in (clean_btn, export_btn):
            btn.setStyleSheet("background: #3b82f6; color: white; padding: 10px; border-radius: 8px;")
        actions.addWidget(clean_btn)
        actions.addWidget(export_btn)
        right_panel.addLayout(actions)
        main_split.addWidget(right_widget)
        main_split.setStretchFactor(1, 2)

        main_layout.addWidget(main_split, 1)

        # BOTTOM BAR
        bottom_bar = QHBoxLayout()
        bottom_bar.addStretch()

        log_btn = self._create_button("View Operations Log", self.view_logs, tooltip="Show operations log")
        bottom_bar.addWidget(log_btn)

        samples = {
            "Time Series": "sample/time_series_sample.csv",
            "Transactional": "sample/transactional_sample.csv",
            "Categorical": "sample/categorical_sample.csv"
        }
        for name, path in samples.items():
            btn = self._create_button(
                f"Load {name} Sample",
                lambda c, p=path: self.upload_file(p),
                tooltip=f"Load sample: {name}",
                style="""
                    QPushButton {
                        background: #10b981; 
                        color: white; 
                        padding: 10px 18px; 
                        border-radius: 8px;
                        font-size: 15px;
                        font-weight: 500;
                    }
                    QPushButton:hover {
                        background: #059669;
                        color: #e0e8f0;
                        border: 1px solid #065f46;
                    }
                    QPushButton:pressed {
                        background: #065f46;
                    }
                """
            )
            bottom_bar.addWidget(btn)
        
        view_out_btn = self._create_button("View Output Files", self.show_output_files, tooltip="Browse every generated file")
        bottom_bar.addWidget(view_out_btn)
      
        main_layout.addLayout(bottom_bar , stretch=0)

        # --- Wrap the main_tab in a QScrollArea so the What-If panel remains reachable ---
        scroll_main = QScrollArea()
        scroll_main.setWidgetResizable(True)

        # set a parent container for the main content to avoid layout doubling issues
        container = QWidget()
        container.setLayout(main_layout)

        scroll_main.setWidget(container)

        # Keep a permanent reference to the splitter for later resizing adjustments
        self._main_splitter = main_split
        # set sensible initial splitter sizes
        try:
            self._main_splitter.setSizes([int(self.width() * 0.66), int(self.width() * 0.34)])
        except Exception:
            pass

        # add the scrollable main tab to tabs
        self.tabs.addTab(scroll_main, "Data Analysis")

        # TAB 2: Model Settings
        self.model_tab = QWidget()
        self.setup_model_settings()
        self.tabs.addTab(self.model_tab, "Model Settings")

        # TAB 3: Download LLM
        self.download_tab = QWidget()
        self.setup_download_tab()
        self.tabs.addTab(self.download_tab, "Download LLM")

        # FINAL: Set tabs as central widget
        self.setCentralWidget(self.tabs)

    def apply_theme(self):
        # unified button style used in both light and dark themes
        btn_style = """
            QPushButton {
                background-color: #3b82f6;
                color: white;
                padding: 8px 12px;
                border-radius: 8px;
            }
            QPushButton:hover {
                background-color: #2563eb;
            }
            QPushButton:pressed {
                background-color: #1e40af;
            }
        """

        if self.dark_mode:
            self.setStyleSheet(f"""
                QMainWindow, QWidget {{ background: #0f172a; color: #e2e8f0; }}
                QLabel {{ color: #e2e8f0; }}
                QTextEdit, QTableWidget {{ background: #1e293b; color: #e2e8f0; border: 1px solid #475569; }}
                {btn_style}
                QGroupBox {{ color: #e2e8f0; border: 1px solid #475569; border-radius: 8px; padding-top: 10px; }}
                QGroupBox::title {{ color: #93c5fd; }}
            """)
            self.theme_btn.setText("Light Mode")
        else:
            self.setStyleSheet(f"""
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #f0f9ff, stop:1 #e0f2fe);
                color: #1e293b;
                {btn_style}
            """)
            self.theme_btn.setText("Dark Mode")

    def toggle_theme(self):
        self.dark_mode = not self.dark_mode
        self.apply_theme()

    def upload_file(self, path=None):
        """
        Handles both:
        - path=None → show file dialog (big Upload button)
        - path="samples/xxx.csv" → load directly (sample buttons)
        """
        if path is None:
            # Big Upload button → show file picker
            path, _ = QFileDialog.getOpenFileName(
                self,
                "Select CSV, Excel, or Text File",
                "",
                "Data Files (*.csv *.xlsx *.xls *.txt);;All Files (*)"
            )
            if not path:
                return  # User cancelled

        if not os.path.exists(path):
            QMessageBox.critical(self, "Error", f"File not found:\n{path}")
            return

        # Start instant analysis
        worker = InstantWorker(path)
        self._register_worker(worker)
        worker.finished.connect(self.on_file_loaded)
        worker.start()
        
        # FIX: Initialize last_issues as empty dict until data loads
        self.last_issues = {}
        
        self.result_box.setHtml(
            "<i style='color:#6366f1; font-size:15px; font-weight:bold;'>"
            "AI analyzing your data..."
            "</i>"
        )

    def _register_worker(self, worker):
        # keep strong reference so Python/GarbageCollector doesn't delete the QThread
        self._workers.append(worker)
        # when worker emits its finished signal remove and schedule deletion
        worker.finished.connect(lambda data, w=worker: self._on_worker_finished(w))

    def _on_worker_finished(self, worker):
        try:
            if worker in self._workers:
                self._workers.remove(worker)
        except Exception:
            pass
        # ensure underlying QThread resources are cleaned up
        try:
            # small wait to let thread fully finish
            worker.wait(50)
        except Exception:
            pass
        try:
            worker.deleteLater()
        except Exception:
            pass

    def closeEvent(self, event):
        # prevent QThread destroyed while still running by waiting or terminating
        running = [w for w in self._workers if w.isRunning()]
        if running:
            resp = QMessageBox.question(self, "Background Tasks Running",
                "Background tasks are still running. Wait for them to finish before exiting?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if resp == QMessageBox.Yes:
                QApplication.setOverrideCursor(Qt.WaitCursor)
                for w in running:
                    try:
                        w.wait()  # block until the thread finishes
                    except Exception:
                        pass
                QApplication.restoreOverrideCursor()
            else:
                # try best-effort termination
                for w in running:
                    try:
                        w.terminate()
                        w.wait(2000)
                    except Exception:
                        pass
        # proceed to close
        super().closeEvent(event)

    def on_file_loaded(self, data):
        self.df = data['df']
        self.graphs = data.get('graphs', [])

        # Safely get rows and columns
        rows = data.get('rows', len(self.df))
        cols = data.get('cols', len(self.df.columns))

        self.update_preview()
        self.setup_whatif_sliders()

        # Build combined display: short bullets + link to full report + anomalies/graphs
        summary = data.get('summary', '')
        ai_insights = data.get('ai_insights', '')              # concise suggestions
        report_path = data.get('report_path', '')               # saved full report path

        # create short bullets from AI report for quick view
        bullets_html = self._ai_report_to_bullets(ai_insights, max_bullets=6)

        display_html = "<h3>Data Summary</h3>"
        if summary:
            display_html += f"<pre style='white-space: pre-wrap; word-wrap: break-word;'>{summary}</pre>"

        display_html += "<h3>Quick AI Recommendations</h3>"
        display_html += bullets_html

        # Link / location of full report (saved to exports)
        if report_path:
            display_html += f"<h3>Full Report</h3><p>Saved to: <b>{report_path}</b></p>"

        # Anomalies info
        anomaly_csv = data.get('anomaly_csv', '')
        if anomaly_csv:
            display_html += f"<h3>Anomalies (sample)</h3><p>Saved: {anomaly_csv}</p>"

        # Graphs list
        if self.graphs:
            display_html += "<h3>Generated Charts</h3><ul>"
            for g in self.graphs:
                display_html += f"<li>{os.path.basename(g)}</li>"
            display_html += "</ul>"

        self.result_box.setHtml(display_html)

        # Success message
        QMessageBox.information(
            self,
            "Success!",
            f"Loaded {rows:,} rows × {cols} columns\n\n"
            "Instant AI analysis completed successfully!\n"
            "Full report saved to output/"
        )

    # add helper to convert AI report to short bullets
    def _ai_report_to_bullets(self, ai_text, max_bullets=6, max_len=120):
        """
        Convert AI textual report into short HTML bullet points.
        - split into candidate lines by newlines and punctuation.
        - keep the most informative lines (non-empty, not headings).
        - trim long lines and limit to max_bullets.
        """
        if not ai_text:
            return "<i>No AI report available.</i>"

        # split into lines, then further into sentences if necessary
        lines = []
        for part in ai_text.splitlines():
            part = part.strip()
            if not part: 
                continue
            # skip headings like "1) Summary" or lines that are purely numeric markers
            if part.strip().startswith(("1)", "2)", "3)", "1.", "2.", "3.", "##", "**")):
                # try to extract remainder after marker
                for sep in ["):", "):", "):", ":", "."]:
                    if sep in part:
                        part = part.split(sep, 1)[-1].strip()
                        break
            # further split long lines into sentences
            if len(part) > max_len:
                # split by sentence-ending punctuation
                sents = re.split(r'(?<=[\.\?\!])\s+', part)
                for s in sents:
                    s = s.strip()
                    if s:
                        lines.append(s)
            else:
                lines.append(part)

        # filter and dedupe, keep short and relevant items
        filtered = []
        seen = set()
        for ln in lines:
            # remove markdown decorations
            clean = re.sub(r'[*_`]+', '', ln).strip()
            if not clean or len(clean) < 10:
                continue
         # reduce repetitions
            key = clean.lower()
            if key in seen:
                continue
            seen.add(key)
            # truncate if too long
            if len(clean) > max_len:
                clean = clean[:max_len-3].rstrip() + "..."
            filtered.append(clean)
            if len(filtered) >= max_bullets:
                break

        # fallback to first N lines if nothing found
        if not filtered:
            parts = [p.strip() for p in ai_text.splitlines() if p.strip()]
            filtered = [p[:max_len] + ("..." if len(p) > max_len else "") for p in parts[:max_bullets]]

        # build HTML list
        html = "<ul style='margin-top:6px;margin-bottom:6px;'>"
        for it in filtered:
            html += f"<li style='margin-bottom:6px;font-size:12.5px;'>{it}</li>"
        html += "</ul>"
        return html

    def update_preview(self):
        if self.df is None:
            return
        prev = self.df.head(50)
        self.table.setRowCount(len(prev))
        self.table.setColumnCount(len(prev.columns))
        self.table.setHorizontalHeaderLabels(prev.columns.astype(str).tolist())
        for i in range(len(prev)):
            for j in range(len(prev.columns)):
                self.table.setItem(i, j, QTableWidgetItem(str(prev.iat[i, j])))
        # allow user to resize; ensure scrollbars appear when needed
        self.table.resizeColumnsToContents()
        # ensure columns are not too narrow; if total width < available, stretch last column
        total_w = sum(self.table.columnWidth(c) for c in range(self.table.columnCount()))
        avail = max(self.table.viewport().width(), 400)
        if total_w < avail and self.table.columnCount() > 0:
            self.table.horizontalHeader().setSectionResizeMode(self.table.columnCount()-1, QHeaderView.Stretch)
        else:
            for c in range(self.table.columnCount()):
                if self.table.columnWidth(c) < 80:
                    self.table.setColumnWidth(c, 100)
                self.table.horizontalHeader().setSectionResizeMode(c, QHeaderView.Interactive)

        # rebalance splitter to give more room to left after data load
        try:
            self._main_splitter.setSizes([int(self.width() * 0.7), int(self.width() * 0.3)])
        except Exception:
            pass

    def setup_whatif_sliders(self):
        # Clear old
        for i in reversed(range(self.whatif_sliders_layout.count())):
            w = self.whatif_sliders_layout.itemAt(i).widget()
            if w:
                w.setParent(None)

        self.sliders.clear()
        cols = self.df.select_dtypes(include='number').columns[:5]
        for col in cols:
            h = QHBoxLayout()
            h.addWidget(QLabel(f"{col}:"))
            slider = QSlider(Qt.Horizontal)
            slider.setRange(-100, 300)
            slider.setValue(0)
            val = QLabel("0%")
            slider.valueChanged.connect(lambda v, l=val: l.setText(f"{v:+d}%"))
            h.addWidget(slider)
            h.addWidget(val)
            container = QWidget()
            container.setLayout(h)
            self.whatif_sliders_layout.addWidget(container)
            self.sliders[col] = slider

    def run_whatif(self):
        if self.df is None:
            return
        changes = {c: s.value() for c, s in self.sliders.items() if s.value() != 0}
        if not changes:
            self.whatif_result.setText("Move at least one slider to see impact!")
            return

        analyzer = WhatIfAnalyzer(self.df)
        sim_df, delta, chart_path, applied = analyzer.simulate(changes)

        self.whatif_result.setText(
            f"<b>Scenario Applied:</b> {', '.join([f'{k} {v:+.0f}%' for k, v in applied.items()])}")
        # keep original pixmap and scale to the label size for responsive behavior
        self.current_chart_pixmap = QPixmap(chart_path)
        if not self.current_chart_pixmap.isNull():
            w = max(100, self.whatif_chart.width() - 20)
            h = max(100, self.whatif_chart.height() - 20)
            scaled = self.current_chart_pixmap.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.whatif_chart.setPixmap(scaled)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # rescale what-if chart pixmap when window resizes
        if getattr(self, 'current_chart_pixmap', None) and not self.current_chart_pixmap.isNull():
            w = max(100, self.whatif_chart.width() - 20)
            h = max(100, self.whatif_chart.height() - 20)
            scaled = self.current_chart_pixmap.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.whatif_chart.setPixmap(scaled)

    def ask_question(self):
        question = self.chat_input.text().strip()
        if not question:
            return

        # Clear the input field after sending
        self.chat_input.clear()

        try:
            # Create the NLQ processor only once
            if not hasattr(self, 'nlq_processor') or self.nlq_processor is None:
                from core.nlq import NLQProcessor
                if not hasattr(self, 'df') or self.df is None:
                    QMessageBox.warning(self, "No Data", "Please load a file first.")
                    return
                self.nlq_processor = NLQProcessor(self.df)

            # Get direct chatbot answer
            answer, chart_path = self.nlq_processor.chat(question)

            # Use the correct result display: self.result_box
            result_widget = self.result_box

            # Display in nice chat style
            result_widget.append(f"<b><span style='color:#1e40af'>You:</span></b> {question}")
            result_widget.append(f"<b><span style='color:#059669'>Analytica:</span></b> {answer}")
            result_widget.append("<hr style='border-top: 1px solid #ccc; margin: 10px 0;'>")

            # Auto-scroll to bottom
            cursor = result_widget.textCursor()
            cursor.movePosition(cursor.End)
            result_widget.setTextCursor(cursor)
            result_widget.ensureCursorVisible()

            # If a chart was generated, try to display it
            if chart_path and os.path.exists(chart_path):
                # Try common chart/image labels
                chart_label = None
                chart_names = ['chart_label', 'image_label', 'plot_label', 'graph_label', 'preview_label']
                for name in chart_names:
                    if hasattr(self, name):
                        chart_label = getattr(self, name)
                        break

                if chart_label:
                    pixmap = QPixmap(chart_path)
                    if not pixmap.isNull():
                        chart_label.setPixmap(
                            pixmap.scaled(800, 500, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                        )
                        chart_label.show()
                    else:
                        result_widget.append("<i>(Chart generated but could not be loaded)</i>")
                else:
                    result_widget.append(f"<i>Chart generated and saved: {chart_path}</i>")

        except Exception as e:
            Logger().error(f"Ask question error: {e}")
            self.result_box.append(f"<span style='color:red'>Error: {str(e)}</span>")
                
    def create_full_bundle(self):
        if self.df is None:
            QMessageBox.warning(self, "No Data", "Load a file first!")
            return

        def task():
            files = [
                self.exporter.generate_fast_report(self.df, self.graphs, "Final Analysis"),
                self.exporter.export_excel(self.df, {'statistics': {}, 'ai_insights': 'Complete Report'}),
                self.exporter.export_cleaned_csv(self.df)
            ]
            zip_path = self.exporter.create_bundle_zip(files)
            return zip_path

        def done(zip_path, err):
            if err:
                QMessageBox.critical(self, "Export Failed", f"Export failed: {err}")
            else:
                QMessageBox.information(self, "Export Complete!", f"Full bundle saved:\n{zip_path}\n\nIncludes: PDF Report • Excel • Cleaned CSV • Graphs")

        self.run_in_bg(task, on_done=done, busy_text="Generating export bundle...")

    # replace open_cleaning_dialog blocking behavior with background preparation
    def open_cleaning_dialog(self):
        if self.df is None:
            QMessageBox.warning(self, "No Data", "Please load a file first!")
            return

        # INSTANT OPEN — use already-computed issues from instant analysis!
        if not hasattr(self, 'last_issues') or self.cleaner is None:
            # Fallback: compute once quickly (only if not done)
            self.cleaner = DataCleaner(self.df)
            self.last_issues = self.cleaner._detect_issues()
            suggestions = self.cleaner.suggest_cleaning(self.last_issues)
        else:
            suggestions = self.cleaner.suggest_cleaning(self.last_issues)

        # Open dialog instantly — no "Please wait"!
        self._show_cleaning_dialog(None, self.last_issues, suggestions, self.cleaner)

    def _show_cleaning_dialog(self, analysis_results, issues, suggestions, cleaner):
        # build dialog UI (mostly same as previous inline code)
        self.cleaner = cleaner
        self.cleaning_dialog = QDialog(self)
        self.cleaning_dialog.setWindowTitle("Assisted Data Cleaning")
        self.cleaning_dialog.resize(1000, 750)
        layout = QVBoxLayout(self.cleaning_dialog)

        layout.addWidget(QLabel("<h3>Detected Issues</h3>"))
        issues_text = QTextEdit()
        issues_text.setReadOnly(True)
        issues_text.setHtml(self._format_issues(issues))
        layout.addWidget(issues_text)

        layout.addWidget(QLabel("<h3>AI-Powered Suggestions</h3>"))
        ai_text = QTextEdit()
        ai_text.setReadOnly(True)
        ai_text.setText(suggestions.get('ai', 'No AI suggestions available.'))
        layout.addWidget(ai_text)

        actions_layout = QGridLayout()
        row = 0
        for action in ['fill_missing', 'drop_duplicates', 'coerce_numeric', 'remove_outliers']:
            if self._action_available(action, issues):
                btn_preview = self._create_button(f"Preview {action.replace('_', ' ').title()}", None)
                btn_apply = self._create_button(f"Apply {action.replace('_', ' ').title()}", None)
                # attach callbacks that run preview/apply in background
                btn_preview.clicked.connect(lambda checked, a=action: self._preview_in_bg(a))
                btn_apply.clicked.connect(lambda checked, a=action: self._apply_in_bg(a))
                actions_layout.addWidget(btn_preview, row, 0)
                actions_layout.addWidget(btn_apply, row, 1)
                row += 1
        layout.addLayout(actions_layout)

        btn_layout = QHBoxLayout()
        undo_btn = self._create_button("Undo Last Action", self.undo_last_cleaning)
        close_btn = self._create_button("Close", self.cleaning_dialog.close)
        btn_layout.addWidget(undo_btn)
        btn_layout.addStretch()
        btn_layout.addWidget(close_btn)
        layout.addLayout(btn_layout)

        self.cleaning_dialog.exec_()

    def _format_issues(self, issues):
        """Convert the issues dict from DataCleaner into nice HTML for display."""
        if not issues:
            return "<p><i>No issues detected — your data looks clean!</i></p>"

        html = "<dl style='margin: 10px 0;'>"
        if 'missing' in issues:
            html += "<dt><b>Missing Values</b></dt><dd><ul>"
            for col, info in issues['missing'].items():
                html += f"<li><b>{col}</b>: {info['count']} missing ({info['pct']:.1f}%)</li>"
            html += "</ul></dd>"

        if 'duplicates' in issues:
            html += f"<dt><b>Duplicate Rows</b></dt><dd>{issues['duplicates']['total_duplicates']} full-row duplicates found</dd>"

        if 'wrong_types' in issues:
            html += "<dt><b>Mixed/Wrong Data Types</b></dt><dd><ul>"
            for col, info in issues['wrong_types'].items():
                html += f"<li><b>{col}</b>: contains non-numeric values that could be cleaned</li>"
            html += "</ul></dd>"

        if 'outliers' in issues:
            html += "<dt><b>Outliers (IQR method)</b></dt><dd><ul>"
            for col, info in issues['outliers'].items():
                html += f"<li><b>{col}</b>: {info['count']} outliers ({info['percentage']:.1f}%)</li>"
            html += "</ul></dd>"

        html += "</dl>"
        return html

    def _action_available(self, action: str, issues: dict) -> bool:
        """Return True if the cleaning action button should be shown."""
        if action == "fill_missing":
            return 'missing' in issues and bool(issues['missing'])
        elif action == "drop_duplicates":
            return 'duplicates' in issues and issues['duplicates'].get('total_duplicates', 0) > 0
        elif action == "coerce_numeric":
            return 'wrong_types' in issues and bool(issues['wrong_types'])
        elif action == "remove_outliers":
            return 'outliers' in issues and bool(issues['outliers'])
        return False

    def _get_action_params(self, action: str):
        """Simple default params — you can expand later with dialogs"""
        if action == "fill_missing":
            return {'col': list(self.cleaner._detect_issues().get('missing', {}).keys())[0], 'method': 'mean'}
        elif action == "drop_duplicates":
            return {}
        elif action == "coerce_numeric":
            return {'col': list(self.cleaner._detect_issues().get('wrong_types', {}).keys())[0]}
        elif action == "remove_outliers":
            return {'col': list(self.cleaner._detect_issues().get('outliers', {}).keys())[0]}
        return {}

    def undo_last_cleaning(self):
        if self.cleaner and hasattr(self.cleaner, 'history') and self.cleaner.history:
            self.df = self.cleaner.undo()
            self.update_preview()
            QMessageBox.information(self, "Undo", "Last cleaning action reverted.")
        else:
            QMessageBox.information(self, "Undo", "No actions to undo.")

    # background preview wrapper
    def _preview_in_bg(self, action):
        params = self._get_action_params(action)
        if params is None:
            return

        def task():
            return self.cleaner.preview(action, params)

        def done(res, err):
            if err:
                QMessageBox.critical(self, "Preview Failed", f"Preview failed: {err}")
                return
            preview = res
            # show preview dialog on main thread
            dialog = QDialog(self)
            dialog.setWindowTitle(f"Preview: {action.replace('_', ' ').title()}")
            dialog.resize(1100, 700)
            layout = QVBoxLayout(dialog)
            layout.addWidget(QLabel(f"<h3>Before ({preview['rows_before']} rows)</h3>"))
            before_table = QTableWidget()
            self._fill_table(before_table, pd.DataFrame(preview['before']))
            layout.addWidget(before_table)
            layout.addWidget(QLabel(f"<h3>After ({preview['rows_after']} rows)</h3>"))
            after_table = QTableWidget()
            self._fill_table(after_table, pd.DataFrame(preview['after']))
            layout.addWidget(after_table)
            close_btn = self._create_button("Close", dialog.close)
            layout.addWidget(close_btn)
            dialog.exec_()

        self.run_in_bg(task, on_done=done, busy_text="Generating preview...")

    # background apply wrapper
    def _apply_in_bg(self, action):
        params = self._get_action_params(action)
        if params is None:
            return

        def task():
            return self.cleaner.apply_cleaning(action, params)

        def done(res, err):
            if err:
                QMessageBox.critical(self, "Apply Failed", f"Apply failed: {err}")
                return
            self.df = res
            self.update_preview()
            QMessageBox.information(self, "Success", f"{action.replace('_', ' ').title()} applied!")

        self.run_in_bg(task, on_done=done, busy_text=f"Applying {action}...")

    def _fill_table(self, table_widget, df):
        """Fill a QTableWidget with a pandas DataFrame."""
        table_widget.setRowCount(len(df))
        table_widget.setColumnCount(len(df.columns))
        table_widget.setHorizontalHeaderLabels(df.columns.astype(str).tolist())
        for i in range(len(df)):
            for j in range(len(df.columns)):
                table_widget.setItem(i, j, QTableWidgetItem(str(df.iat[i, j])))

    def view_logs(self):
        log_path = "output/Analyticapro_operations.log"
        if os.path.exists(log_path):
            try:
                with open(log_path, "r", encoding="utf-8") as f:
                    content = f.read() or "No operations logged yet."
            except Exception as e:
                content = f"Error reading log: {e}"
        else:
            content = "Log file not found."

        msg = QMessageBox(self)
        msg.setWindowTitle("AnalyticaPro Operations Log")
        msg.setText(content)
        msg.setDetailedText(content)
        msg.setTextInteractionFlags(Qt.TextSelectableByMouse)
        msg.resize(900, 600)
        msg.exec_()

    # NEW METHOD: Model Settings Tab
    def setup_model_settings(self):
        layout = QVBoxLayout(self.model_tab)
        layout.setContentsMargins(30, 30, 30, 30)

        title = QLabel("Model Settings")
        title.setStyleSheet("font-size: 28px; font-weight: bold; color: #1e40af;")
        layout.addWidget(title)

        form = QFormLayout()

        self.model_combo = QComboBox()
        self.model_combo.addItems([
            "gemma2:2b (Fastest + Best)",
            "phi3:mini (Very Fast)",
            "llama3.2:8b (Great Quality)",
            "qwen2:7b (Smart & Fast)",
            "mistral:7b (Balanced)",
            "Custom..."  
        ])
        form.addRow("Current Model:", self.model_combo)

        self.backend_combo = QComboBox()
        self.backend_combo.addItems(["Ollama (Recommended)", "LM Studio", "llama.cpp", "OpenAI API"])
        form.addRow("Backend:", self.backend_combo)
        
        self.url_input = QLineEdit("http://127.0.0.1:11434")
        self.url_input.setEnabled(False)  
        form.addRow("API URL:", self.url_input)
        test_layout = QHBoxLayout()
        self.test_btn = self._create_button(
            "Test Connection",
            self.test_model_connection,
            tooltip="Test model connection"
        )
        # FIX: Define test_status before using it
        self.test_status = QLabel("Not tested")
        self.test_status.setStyleSheet("font-weight: bold;")
        test_layout.addWidget(self.test_btn)
        test_layout.addWidget(self.test_status)
        test_layout.addStretch()
        form.addRow(test_layout)

        self.vram_label = QLabel("")
        self.vram_label.setStyleSheet("font-size: 16px; color: #6366f1; font-weight: bold;")
        form.addRow("VRAM Required:", self.vram_label)

                # ===== CUSTOM MODEL =====
        line = QFrame(); line.setFrameShape(QFrame.HLine); line.setStyleSheet("background:#cbd5e1;")
        form.addRow(line)  # visual separator

        form.addRow(QLabel("<b>Custom Model (advanced)</b>"))

        self.custom_backend = QComboBox()
        self.custom_backend.addItems(["Ollama", "LM Studio", "llama.cpp"])
        form.addRow("Backend:", self.custom_backend)

        self.custom_model_edit = QLineEdit()
        self.custom_model_edit.setPlaceholderText("llama3.1:70b  or  C:\\models\\my-model.gguf")
        form.addRow("Model name / path:", self.custom_model_edit)

        self.custom_url_edit = QLineEdit("http://localhost:11434")
        form.addRow("API URL:", self.custom_url_edit)

        save_custom_btn = self._create_button("Save Custom", self.save_custom_model)
        form.addRow(save_custom_btn)

        # ===== WIRE-UP =====
        self._load_custom_settings()          # read saved values on start
        self.model_combo.currentTextChanged.connect(self._on_model_change)
        
        layout.addLayout(form)
        layout.addStretch()

        # Load current model
        self.model_combo.currentTextChanged.connect(self.update_vram_info)
        self.update_vram_info()
        
        self.lang_combo = QComboBox()
        self.lang_combo.addItems([tr("english"), tr("italian")])
        self.lang_combo.currentTextChanged.connect(self.change_language)
        form.addRow(tr("language"), self.lang_combo)

    def _load_custom_settings(self):
        settings = QSettings("Analytica", "Analytica")
        self.custom_model_edit.setText(settings.value("custom_model", ""))
        self.custom_url_edit.setText(settings.value("custom_url", "http://localhost:11434"))
        self.custom_backend.setCurrentText(settings.value("custom_backend", "Ollama"))

    def _on_model_change(self, text):
        if text == "Custom...":
            self._apply_custom_model()
        else:
            self.url_input.setEnabled(False)
            self.url_input.setText("http://localhost:11434")
            
    def save_custom_model(self):
        settings = QSettings("Analytica", "Analytica")
        settings.setValue("custom_model", self.custom_model_edit.text())
        settings.setValue("custom_url",   self.custom_url_edit.text())
        settings.setValue("custom_backend", self.custom_backend.currentText())
        QMessageBox.information(self, "Saved", "Custom model settings saved!")
        self._apply_custom_model()   # use it immediately
        
    def update_vram_info(self):
        model = self.model_combo.currentText().split()[0]
        vram_map = {
            "gemma2:2b": "≈4.2 GB", "phi3:mini": "≈2.3 GB",
            "llama3.2:8b": "≈6.7 GB", "qwen2:7b": "≈5.5 GB", "mistral:7b": "≈5.0 GB"
        }
        self.vram_label.setText(vram_map.get(model, "Unknown"))

    def _apply_custom_model(self):
        custom = self.custom_model_edit.text().strip()
        if custom:
            # put “Custom...” in the main combo
            self.model_combo.setCurrentText("Custom...")
            # lock URL to custom value
            self.url_input.setText(self.custom_url_edit.text())
            self.url_input.setEnabled(True)
        else:
            # revert to presets
            self.url_input.setEnabled(False)
            self.url_input.setText("http://localhost:11434")
            
    def test_model_connection(self):
        self.test_status.setText("Testing...")
        self.test_status.setStyleSheet("color: orange; font-weight: bold;")
        threading.Thread(target=self._test_connection_thread, daemon=True).start()

    def _test_connection_thread(self):
        if not is_ollama_running():
            self.test_status.setText("Failed (Ollama not running)")
            self.test_status.setStyleSheet("color: red; font-weight: bold;")
            return

        try:
            model = get_fast_model()  # Auto-uses phi3:mini if available, else gemma2:2b
            response = ollama.chat(
                model=get_fast_model(),
                messages=[{'role': 'user', 'content': 'Hi'}],
                options={'num_predict': 5}  # Small response for quick test
            )
            self.test_status.setText("Connected ✓")
            self.test_status.setStyleSheet("color: green; font-weight: bold;")
        except Exception as e:
            error_str = str(e).lower()
            if "model" in error_str and ("not found" in error_str or "required" in error_str):
                self.test_status.setText("Failed (Model missing - pull it via Download LLM tab)")
            elif "connect" in error_str or "refused" in error_str:
                self.test_status.setText("Failed (Cannot reach Ollama server)")
            else:
                self.test_status.setText(f"Failed ({str(e)[:50]})")
            self.test_status.setStyleSheet("color: red; font-weight: bold;")
        
        # NEW METHOD: Download LLM Tab

    def setup_download_tab(self):
        layout = QVBoxLayout(self.download_tab)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(20)

        title = QLabel("Download Recommended Models")
        title.setStyleSheet("font-size: 32px; font-weight: bold; color: #1e40af;")
        layout.addWidget(title)

        info = QLabel("The app automatically uses the best available model on your PC.\n"
                    "We recommend starting with phi3:mini (fastest) or gemma2:2b (best quality).")
        info.setStyleSheet("font-size: 16px; color: #6366f1;")
        layout.addWidget(info)

        # Model list with smart status
        models = [
            ("gemma2:2b",    "gemma2:2b → Best quality + speed",          "4.2 GB"),
            ("phi3:mini",    "phi3:mini → Fastest, lowest RAM",           "2.3 GB"),
            ("llama3.2:3b",  "llama3.2:3b → Great quality, lightweight",  "2.0 GB"),
            ("qwen2:1.5b",   "qwen2:1.5b → Very fast & smart",            "1.0 GB"),
            ("mistral:7b",   "mistral:7b → Balanced performance",         "4.1 GB"),
        ]

        # Get installed models once
        installed_models = set()
        try:
            if ollama and hasattr(ollama, 'list'):
                listed = ollama.list()
                if isinstance(listed, dict) and 'models' in listed:
                    installed_models = {m['name'].split(':')[0] + ':' + m['name'].split(':')[1]
                                    for m in listed['models'] if ':' in m.get('name', '')}
        except:
            pass  # Ollama not running or not installed → show all as missing

        for tag, description, size in models:
            row = QHBoxLayout()
            row.setSpacing(15)

            # Status label
            if tag in installed_models:
                status = QLabel("Installed")
                status.setStyleSheet("color: green; font-weight: bold; font-size: 15px;")
            else:
                status = QLabel("Not installed")
                status.setStyleSheet("color: #dc2626; font-size: 14px;")

            desc_label = QLabel(f"{description}")
            desc_label.setStyleSheet("font-size: 16px;")

            size_label = QLabel(f"• {size}")
            size_label.setStyleSheet("color: #6b7280; font-size: 14px;")

            # Button
            if tag in installed_models:
                btn = QPushButton("Installed")
                btn.setEnabled(False)
                btn.setStyleSheet("background: #dcfce7; color: #166534;")
            else:
                btn = QPushButton("Setup Instructions")
                btn.setStyleSheet("background: #3b82f6; color: white; padding: 10px;")
                btn.clicked.connect(lambda _, t=tag, d=description: self.show_model_setup(t, d))

            row.addWidget(status)
            row.addWidget(desc_label)
            row.addWidget(size_label)
            row.addStretch()
            row.addWidget(btn)

            layout.addLayout(row)

        layout.addStretch()

    def download_model(self, btn):
        """
        Legacy download entry point kept for compatibility (previous code used DownloadWorker).
        Now it simply shows the model setup popup for the attached tag.
        """
        tag = getattr(btn, 'tag', None)
        name = getattr(btn, 'text', tag)
        if not tag:
            return
        # show setup instructions modal instead of auto-running commands
        self.show_model_setup(tag, tag)

    def show_model_setup(self, model_tag: str, model_display: str):
        """
        Show a modal popup with setup instructions for the given model.
        Follows exact structure requested by user:
          Title: '<Model Name> Setup'  (uses the exact model_tag)
          Body:
            - If Ollama installed: "Open CMD and run: ollama pull <model-name>"
            - If not installed: download link + exact simple install steps (no commands run)
        """
        dlg = QDialog(self)
        # Use the exact model tag for the title, per requirement
        dlg.setWindowTitle(f"{model_tag} Setup")
        dlg.setModal(True)
        dlg.resize(680, 360)

        v = QVBoxLayout(dlg)
        # show a compact header with both tag and display for clarity
        header = QLabel(f"<h2 style='margin:6px 0;'>{model_tag} Setup</h2>")
        v.addWidget(header)

        installed = bool(shutil.which("ollama"))

        body = QTextBrowser()
        body.setOpenExternalLinks(True)
        body.setStyleSheet("""
            QTextBrowser { 
                background: transparent; 
                border: 0; 
                font-size: 13px; 
                color: inherit; 
            }
        """)

        if installed:
            # Ollama exists: show the exact one-line instruction requested
            html = f"""
            <p>Ollama is installed on this machine.</p>
            <p><b>Open CMD and run:</b></p>
            <pre style="background:#f3f4f6; padding:10px; border-radius:6px; color:#0f172a;">
ollama pull {model_tag}
            </pre>
            <p>This popup only shows instructions; it does NOT run commands automatically.</p>
            """
        else:
            # Ollama missing: show exact download link and the explicit steps requested
            html = f"""
            <p>Ollama is not detected on this system.</p>
            <p><b>Download Ollama:</b> <a href="https://ollama.com/download">https://ollama.com/download</a></p>
            <p><b>Simple install steps:</b></p>
            <ol>
              <li>Download and install Ollama</li>
              <li>Open CMD</li>
              <li>Check installation with:
                <pre style="background:#f3f4f6; padding:6px; border-radius:6px;">ollama --version</pre>
              </li>
              <li>Run:
                <pre style="background:#f3f4f6; padding:10px; border-radius:6px;">ollama pull {model_tag}</pre>
              </li>
            </ol>
            <p>This popup only displays instructions; it will NOT run these commands automatically.</p>
            """

        body.setHtml(html)
        v.addWidget(body)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = self._create_button("Close", dlg.close)
        btn_row.addWidget(close_btn)
        v.addLayout(btn_row)

        # Keep styling consistent with app theme
        dlg.setStyleSheet("""
            QDialog { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #f8fafc, stop:1 #eef2ff); color: #0f172a; }
            QLabel { color: #0f172a; }
            QTextBrowser { color: #0f172a; }
        """)

        dlg.exec_()

    # Add run_in_bg here to reliably run background tasks (used by Create Full Bundle and Cleaning)
    def run_in_bg(self, fn, on_done=None, busy_text="Working...", *args, **kwargs):
        """
        Run fn(*args, **kwargs) in background using FuncWorker.
        on_done will be called as on_done(result, error) on the main thread when finished.
        A simple modal QProgressDialog is shown while the task runs.
        """
        prog = QProgressDialog(busy_text, None, 0, 0, self)
        prog.setWindowTitle("Please wait")
        prog.setWindowModality(Qt.ApplicationModal)
        prog.setCancelButton(None)
        prog.setMinimumDuration(200)
        try:
            prog.show()
        except Exception:
            # fallback: ignore GUI show issues
            pass

        worker = FuncWorker(fn, *args, **kwargs)
        # keep reference
        self._bg_workers.append(worker)

        def _on_finished(res, err):
            try:
                prog.close()
            except Exception:
                pass
            # remove strong reference
            try:
                if worker in self._bg_workers:
                    self._bg_workers.remove(worker)
            except Exception:
                pass
            # call callback on main thread
            if on_done:
                try:
                    on_done(res, err)
                except Exception as e:
                    Logger().warning(f"run_in_bg on_done error: {e}")
            try:
                worker.deleteLater()
            except Exception:
                pass

        worker.finished.connect(_on_finished)
        worker.start()
        return worker
    
        # ----------  OUTPUT-FILE VIEWER  ----------
    def show_output_files(self):
        """Modal that lists every file inside /output/ grouped by sub-folder."""
        dlg = QDialog(self)
        dlg.setWindowTitle("Generated Output Files")
        dlg.resize(900, 700)
        dlg.setStyleSheet(self.styleSheet())  # reuse main theme

        scroll = QScrollArea(dlg)
        scroll.setWidgetResizable(True)
        container = QWidget()
        master = QVBoxLayout(container)
        master.setAlignment(Qt.AlignTop)

        root = ensure_dir("output")
        folders = ["analysis", "bundles", "excel", "graphs", "reports"]  # order to display
        for folder in folders:
            path = os.path.join(root, folder)
            if not os.path.isdir(path):
                continue
            files = [f for f in os.listdir(path)
                     if os.path.isfile(os.path.join(path, f))]
            if not files:
                continue

            # heading
            heading = QLabel(folder.replace("_", " ").title())
            heading.setStyleSheet("font-weight:bold; font-size:15px; padding-top:10px;")
            master.addWidget(heading)

            # grid for this folder
            grid = QGridLayout()
            grid.setSpacing(10)
            for idx, fname in enumerate(files):
                self._add_file_widget(os.path.join(path, fname), fname, grid, idx)
            master.addLayout(grid)
            master.addWidget(QFrame())  # small separator

        scroll.setWidget(container)

        # close button at bottom
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(dlg.close)

        layout = QVBoxLayout(dlg)
        layout.addWidget(scroll)
        layout.addWidget(close_btn)
        dlg.exec_()

    def _add_file_widget(self, full_path, fname, grid, idx):
        """Create a small widget for a single file (thumb + open button)."""
        row, col = divmod(idx, 3)  # 3 columns
        frame = QFrame()
        frame.setFrameStyle(QFrame.StyledPanel)
        frame.setMaximumWidth(250)
        vbox = QVBoxLayout(frame)

        # thumbnail or icon
        mime, _ = mimetypes.guess_type(full_path)
        lbl = QLabel()
        lbl.setMinimumHeight(120)
        lbl.setAlignment(Qt.AlignCenter)
        if mime and mime.startswith("image/"):
            pm = QPixmap(full_path)
            if not pm.isNull():
                lbl.setPixmap(pm.scaled(220, 110, Qt.KeepAspectRatio,
                                        Qt.SmoothTransformation))
        else:
            ext = os.path.splitext(fname)[1][1:].upper()
            lbl.setText(f"<b>{ext}</b><br>{self._fmt_size(full_path)}")
            lbl.setStyleSheet("color:#6366f1;")
        vbox.addWidget(lbl)

        # filename
        name_lbl = QLabel(fname)
        name_lbl.setWordWrap(True)
        name_lbl.setMaximumHeight(40)
        vbox.addWidget(name_lbl)

        # open button
        open_btn = QPushButton("Open")
        open_btn.clicked.connect(lambda: self._open_file(full_path))
        vbox.addWidget(open_btn)

        grid.addWidget(frame, row, col)

    def _fmt_size(self, path):
        """Human-readable file size."""
        size = os.path.getsize(path)
        for unit in ["B", "KB", "MB"]:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} GB"

    def _open_file(self, path):
        """Cross-platform open file/directory."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if os.name == "nt":  # Windows
                os.startfile(path)
            elif os.uname().sysname == "Darwin":  # macOS
                subprocess.run(["open", path], check=False)
            else:  # Linux
                subprocess.run(["xdg-open", path], check=False)
        except Exception as e:
            QMessageBox.warning(self, "Cannot open",
                              f"Failed to open file:\n{path}\n\n{str(e)}")
        finally:
            QApplication.restoreOverrideCursor()
    # ----------  END OUTPUT-FILE VIEWER  ----------
    
        
    def change_language(self, text):
        lang = "it" if text.lower().startswith("ita") else "en"
        set_language(lang)
        QMessageBox.information(self, tr("language"), "Restart Analytica to apply language change.")
        
 # ---------- AUTO-OLLAMA ----------
def _start_ollama_if_needed():
    """Start Ollama on localhost if not already listening."""
    try:
        s = socket.create_connection(("localhost", 11434), timeout=0.5)
        s.close()
        return  # already up
    except Exception:
        pass

    try:
        # silent background start
        subprocess.Popen(
            ["ollama", "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        # wait max 5 s for socket
        for _ in range(10):
            try:
                socket.create_connection(("localhost", 11434), timeout=0.5).close()
                return
            except Exception:
                time.sleep(0.5)
    except FileNotFoundError:
        pass  # ollama not installed → graceful fallback


def _pull_mini_model():
    """ pull the smallest working model."""
    try:
        import ollama
        ollama.pull("phi3:mini")
    except Exception:
        pass  # offline / no internet → ignore
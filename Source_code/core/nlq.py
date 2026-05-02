# core/nlq.py
# Pure Chatbot Version using PandasAI + Ollama

import os
import pandas as pd
from utils.logger import Logger

# Try to import PandasAI and LangChain-Ollama components
try:
    from pandasai import SmartDataframe
    from pandasai.llm import Ollama as PandasAIOllama
    PANDASAI_AVAILABLE = True
except ImportError:
    SmartDataframe = None
    PandasAIOllama = None
    PANDASAI_AVAILABLE = False

# Fallback: direct ollama import for basic descriptive answers
try:
    import ollama
    OLLAMA_AVAILABLE = True
except Exception:
    ollama = None
    OLLAMA_AVAILABLE = False


def is_ollama_running():
    import socket
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(2)
        result = sock.connect_ex(('127.0.0.1', 11434))
        sock.close()
        return result == 0
    except Exception:
        return False


def is_descriptive_question(question: str) -> bool:
    """Return True if question is descriptive (no code needed)."""
    descriptive_keywords = [
        "what is", "what are", "tell me", "describe", "explain", "list", "show me",
        "columns", "fields", "structure", "info", "about", "summary"
    ]
    q = question.lower()
    return any(k in q for k in descriptive_keywords)


def get_fast_model():
    """Return user's custom model or best available fallback."""
    from PyQt5.QtCore import QSettings
    settings = QSettings("Analytica", "Analytica")
    custom = settings.value("custom_model", "").strip()
    if custom:
        return custom
    return 'llama3.1:8b'          # best quality you have


class NLQProcessor:
    """
    Pure Chatbot NLQ Processor
    - Asks Ollama via PandasAI → direct English answers + charts
    - Falls back to simple descriptive response if PandasAI not installed
    """

    def __init__(self, df: pd.DataFrame):
        self.df = df.copy()
        self.logger = Logger()
        self.model_name = get_fast_model()

        self.smart_df = None
        if PANDASAI_AVAILABLE and is_ollama_running():
            try:
                llm = PandasAIOllama(model=self.model_name)
                self.smart_df = SmartDataframe(
                    self.df,
                    config={
                        "llm": llm,
                        "enable_cache": False,
                        "conversational": True,
                        "verbose": False,
                        "save_charts": True,
                        "save_charts_path": "output/graphs",
                    }
                )
                self.logger.info(f"PandasAI chatbot initialized with model: {self.model_name}")
            except Exception as e:
                self.logger.warning(f"PandasAI init failed: {e}")
                self.smart_df = None
        else:
            self.logger.warning("PandasAI not available or Ollama not running. Falling back to basic mode.")

    # ----------------------------------------------------------
    # NEW DESCRIPTIVE-ONLY ANSWER
    # ----------------------------------------------------------
    def _descriptive_answer(self, question: str) -> str:
        cols = ', '.join(self.df.columns)
        sample = self.df.head(3).to_string(index=False)
        prompt = f"""
You are a helpful data analyst. The user asked: "{question}"

Dataset info:
- Rows: {len(self.df)}
- Columns: {cols}
- Sample data:
{sample}

Answer in 2–3 short, natural sentences. Do not show code.
"""
        try:
            response = ollama.chat(
                model=get_fast_model(),
                messages=[{"role": "user", "content": prompt}],
                options={"temperature": 0.3, "num_predict": 120}
            )
            return response['message']['content'].strip()
        except Exception as e:
            return f"AI is unavailable right now. Error: {str(e)}"

    # ----------------------------------------------------------
    # MAIN ENTRY POINT (ROUTING ADDED)
    # ----------------------------------------------------------
    def chat(self, question: str):
        """
        Main method: ask a question → get direct answer.
        Returns: (response_text: str, chart_path: str or None)
        """
        if not question.strip():
            return "Please ask a question about the data.", None

        self.logger.log_operation('Chat Query', f"User: {question}")

        # >>> INTENT ROUTING <<<
        if is_descriptive_question(question):
            return self._descriptive_answer(question), None

        # Preferred: Use PandasAI for full smart analysis + charts
        if self.smart_df is not None:
            try:
                result = self.smart_df.chat(question)

                # PandasAI returns:
                # - str → direct answer
                # - pd.DataFrame → table
                # - str ending with .png → chart path
                if isinstance(result, str):
                    if result.lower().endswith(('.png', '.jpg', '.jpeg')) and os.path.exists(result):
                        return "Here's the chart:", result
                    else:
                        return result, None
                elif isinstance(result, pd.DataFrame):
                    return result.head(20).to_string(index=False), None
                else:
                    return str(result), None

            except Exception as e:
                self.logger.error(f"PandasAI chat error: {e}")
                return f"Sorry, I couldn't process that question: {str(e)}", None

        # Fallback: Simple descriptive answer using raw Ollama (if available)
        elif OLLAMA_AVAILABLE and is_ollama_running():
            try:
                cols = ', '.join(self.df.columns)
                sample = self.df.head(3).to_string(index=False)
                dtypes = str(self.df.dtypes.to_dict())

                prompt = f"""
You are a helpful data analyst chatting with a user about their dataset.

Dataset info:
- Rows: {len(self.df)}
- Columns: {cols}
- Sample data:
{sample}

Data types: {dtypes}

User question: {question}

Answer naturally and conversationally in 2-4 sentences. Be helpful and clear.
If the question requires calculation, say what the result is directly.
Do not show code or technical details.

Answer:
"""

                response = ollama.chat(
                    model=self.model_name,
                    messages=[{"role": "user", "content": prompt}],
                    options={"temperature": 0.3, "num_predict": 200}
                )
                answer = response['message']['content'].strip()
                return answer, None

            except Exception as e:
                self.logger.error(f"Fallback Ollama chat failed: {e}")
                return "AI is unavailable right now. Please try again later.", None

        else:
            return "AI features are currently unavailable (Ollama not running or packages missing).", None
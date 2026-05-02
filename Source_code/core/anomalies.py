# core/anomalies.py
import pandas as pd
import numpy as np
from utils.logger import Logger
from utils.helpers import get_numeric_columns

try:
    import ollama

    OLLAMA_AVAILABLE = True
except ImportError:
    OLLAMA_AVAILABLE = False


class AnomalyDetector:
    def __init__(self, df):
        self.df = df.copy()
        self.logger = Logger()
        self.anomalies = {}

    def detect(self):
        cols = get_numeric_columns(self.df)
        self.anomalies = self._iqr_method(cols)
        return self.anomalies

    def _iqr_method(self, columns):
        results = {}
        for col in columns:
            s = self.df[col].dropna()
            if len(s) < 4: continue
            Q1, Q3 = s.quantile([0.25, 0.75])
            IQR = Q3 - Q1
            lower, upper = Q1 - 1.5 * IQR, Q3 + 1.5 * IQR
            outliers = s[(s < lower) | (s > upper)]
            if len(outliers) > 0:
                results[col] = {
                    'count': len(outliers),
                    'percentage': round(len(outliers) / len(s) * 100, 2),
                    'values': outliers.head(8).tolist()
                }
        return results

    @staticmethod
    def ai_explain_anomalies(anomalies: dict):
        logger = Logger()

        if not OLLAMA_AVAILABLE:
            return "AI explanation unavailable – install Ollama + phi3:mini for local AI insights"

        anomaly_data = {c: d for c, d in anomalies.items() if d}
        if not anomaly_data:
            return "No significant outliers detected – data looks clean!"

        summary_str = "Detected Anomalies (Outliers using IQR method):\n"
        for col, data in list(anomaly_data.items())[:5]:
            summary_str += (
                f"- **{col}**: {data['count']} outliers ({data['percentage']:.1f}% of values)\n"
                f"  Example extreme values: {', '.join(map(str, data['values'][:5]))}\n"
            )

        prompt = (
            "You are a senior data quality analyst. Explain in plain English the business impact "
            "of these outliers. Be concise: 3–4 bullet points. Always mention the column name and outlier count."
            "\n\n---\n\n"
            f"{summary_str}"
        )

        try:
            import ollama
            resp = ollama.chat(model='phi3:mini', messages=[{'role': 'user', 'content': prompt}])
            return resp['message']['content'].strip()
        except Exception as e:
            logger.warning(f"Anomaly AI failed: {e}")
            return f"AI explanation failed (Ollama not responding). Error: {str(e)}"
# core/correlations.py
import pandas as pd

try:
    import ollama

    OLLAMA_AVAILABLE = True
except ImportError:
    OLLAMA_AVAILABLE = False

from utils.helpers import get_numeric_columns


class CorrelationAnalyzer:
    def __init__(self, df):
        self.df = df.copy()

    def analyze(self):
        cols = get_numeric_columns(self.df)
        if len(cols) < 2:
            return {'top_pairs': []}

        matrix = self.df[cols].corr().abs()
        pairs = matrix.unstack().sort_values(ascending=False)
        pairs = pairs[pairs < 1.0].drop_duplicates()
        top = pairs.head(10)

        results = []
        for (c1, c2), val in top.items():
            strength = "Very Strong" if val >= 0.9 else "Strong" if val >= 0.7 else "Moderate"
            results.append({'col1': c1, 'col2': c2, 'corr': round(val, 3), 'strength': strength})

        return {'top_pairs': results}

    @staticmethod
    def ai_insights_correlations(pairs: list):
        logger = Logger()

        if not OLLAMA_AVAILABLE:
            return "AI insights unavailable – install Ollama + phi3:mini"

        if not pairs:
            return "No strong correlations detected between numeric columns."

        top_pairs_text = "\n".join([
            f"• {p['col1']} ↔ {p['col2']}: {p['corr']:+.3f} ({p['strength']} correlation)"
            for p in pairs[:6]
        ])

        prompt = (
            "You are a senior business data scientist. Based ONLY on these correlations, "
            "generate 3–5 actionable business insights or hypotheses. "
            "Every insight MUST mention both column names and the exact correlation value."
            "\n\nTop Correlations:\n"
            f"{top_pairs_text}"
        )

        try:
            import ollama
            resp = ollama.chat(model='phi3:mini', messages=[{'role': 'user', 'content': prompt}])
            return resp['message']['content'].strip()
        except Exception as e:
            logger.warning(f"Correlation AI failed: {e}")
            return f"AI insights failed. Is Ollama running? Error: {str(e)}"
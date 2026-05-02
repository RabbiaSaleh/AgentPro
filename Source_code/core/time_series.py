# core/time_series.py  ← FAST VERSION
import pandas as pd

class TimeSeriesAnalyzer:
    def __init__(self, df):
        self.df = df.copy()

    def analyze(self):
        date_cols = [c for c in self.df.columns if pd.api.types.is_datetime64_any_dtype(self.df[c])]
        has_ts = len(date_cols) > 0
        return {
            'has_time_series': has_ts,
            'date_column': date_cols[0] if date_cols else None,
            'ai_insights': "Time series detected" if has_ts else "No date column found"
        }
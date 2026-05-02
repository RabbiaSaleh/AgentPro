# core/analyzer.py
import pandas as pd
import numpy as np
from utils.logger import Logger
from utils.helpers import get_numeric_columns

try:
    import ollama

    OLLAMA_AVAILABLE = True
except ImportError:
    OLLAMA_AVAILABLE = False

from core.anomalies import AnomalyDetector


class DataAnalyzer:
    def __init__(self, df):
        self.df = df.copy()
        self.logger = Logger()
        self.results = {}

    def analyze(self):
        self.results['basic_info'] = self._basic_info()
        self.results['statistics'] = self._statistical_analysis()
        self.results['missing_data'] = self._missing_data_analysis()
        self.results['duplicates'] = self._duplicate_analysis()
        self.results['cleaning_issues'] = self._detect_cleaning_issues()
        return self.results

    def _basic_info(self):
        memory_usage_mb = self.df.memory_usage(deep=True).sum() / (1024 * 1024)
        return {'rows': len(self.df), 'columns': len(self.df.columns), 'memory_usage': round(memory_usage_mb, 2)}

    def _statistical_analysis(self):
        stats = {}
        for col in get_numeric_columns(self.df):
            s = pd.to_numeric(self.df[col], errors='coerce')
            if s.notna().sum() == 0:
                continue
            stats[col] = {
                'mean': round(s.mean(), 2),
                'median': round(s.median(), 2),
                'std': round(s.std(), 2),
                'min': s.min(),
                'max': s.max(),
            }
        return stats

    def _missing_data_analysis(self):
        missing = {}
        for col in self.df.columns:
            null_count = self.df[col].isnull().sum()
            empty_str_count = (self.df[col] == '').sum() if self.df[col].dtype == 'object' else 0
            total_missing = int(null_count + empty_str_count)
            if total_missing > 0:
                missing[col] = {'count': total_missing}
        return missing

    def _duplicate_analysis(self):
        dup = self.df.duplicated().sum()
        return {'total_duplicates': int(dup), 'unique_rows': len(self.df) - int(dup)}

    def _detect_cleaning_issues(self):
        issues = {}
        if self.results['missing_data']:
            issues['missing'] = self.results['missing_data']
        if self.results['duplicates']['total_duplicates'] > 0:
            issues['duplicates'] = True

        wrong_types = []
        for col in self.df.columns:
            if self.df[col].dtype == 'object':
                sample = self.df[col].dropna().astype(str).head(500)
                if sample.empty: continue
                cleaned = sample.str.replace(r'[^\d.-]', '', regex=True)
                try:
                    converted = pd.to_numeric(cleaned, errors='raise')
                    valid_ratio = converted.notna().mean()
                    if valid_ratio >= 0.8:
                        wrong_types.append(col)
                except:
                    continue
        if wrong_types:
            issues['wrong_types'] = wrong_types
        return issues

    @staticmethod
    def generate_insights_from_stats(results: dict):
        """LLM call that runs in parallel."""
        logger = Logger()

        if not OLLAMA_AVAILABLE:
            return "AI insights unavailable (optional)\n\nInstall Ollama + phi3:mini for local AI."

        try:
            stats_summary = {
                'Dataset_Size': results['basic_info'],
                'Data_Quality': {
                    'Total_Duplicates': results['duplicates']['total_duplicates'],
                    'Missing_Values_Count': sum(v['count'] for v in results['missing_data'].values()) if results['missing_data'] else 0,
                    'Numeric_Stats': {col: results['statistics'][col] for col in list(results['statistics'].keys())[:5]}
                }
            }

            summary_str = f"General Statistics:\n{stats_summary['Dataset_Size']}\n"
            summary_str += f"Quality Summary:\n{stats_summary['Data_Quality']}\n"
            summary_str += "\nTop Column Statistics:\n"
            for col, stats in stats_summary['Data_Quality']['Numeric_Stats'].items():
                summary_str += f"- {col}: Mean={stats['mean']:.2f}, Median={stats['median']:.2f}, Std={stats['std']:.2f}, Min={stats['min']:.2f}, Max={stats['max']:.2f}\n"

            prompt = (
                "You are an expert business analyst. Your task is to generate 5 concise, "
                "data-backed, business-focused insights based **ONLY** on the statistics provided below. "
                "Each insight must be a short bullet point and **must** include a concrete number from the data."
                "\n\n---\n\n"
                f"{summary_str}"
            )

            import ollama  # local import inside try block
            resp = ollama.chat(model='phi3:mini', messages=[{'role': 'user', 'content': prompt}])
            return resp['message']['content'].strip()

        except Exception as e:
            logger.warning(f"AI insight failed: {e}")
            return f"Local AI temporarily unavailable. Make sure Ollama is running and phi3:mini is pulled.\nError: {str(e)}"
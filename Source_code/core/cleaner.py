# core/cleaner.py
import pandas as pd
import numpy as np
from utils.logger import Logger

# Optional Ollama integration (non-fatal)
try:
    import ollama
    OLLAMA_AVAILABLE = True
except Exception:
    ollama = None
    OLLAMA_AVAILABLE = False


class DataCleaner:
    def __init__(self, df: pd.DataFrame):
        # ...existing code...
        self.original_df = df.copy()
        self.df = df.copy()
        self.logger = Logger()
        self.history = []  # For undo

    def _detect_issues(self):
        """Return a structured dict describing common data issues."""
        issues = {}
        df = self.df

        # missing values
        missing = {}
        for col in df.columns:
            cnt = int(df[col].isna().sum())
            if cnt > 0:
                missing[col] = {'count': cnt, 'pct': float(cnt) / max(1, len(df)) * 100.0}
        if missing:
            issues['missing'] = missing

        # duplicates (full-row)
        dup_count = int(df.duplicated().sum())
        if dup_count > 0:
            issues['duplicates'] = {'total_duplicates': dup_count}

        # wrong/mixed types: for object columns try coercion to numeric and count non-convertibles
        wrong_types = {}
        for col in df.select_dtypes(include=['object', 'string']).columns:
            coerced = pd.to_numeric(df[col], errors='coerce')
            non_numeric = int(coerced.isna().sum())
            if non_numeric > 0 and non_numeric < len(df):
                wrong_types[col] = {'non_numeric': non_numeric}
        if wrong_types:
            issues['wrong_types'] = wrong_types

        # outliers (IQR) for numeric columns
        outliers = {}
        for col in df.select_dtypes(include=[np.number]).columns:
            col_nonnull = df[col].dropna()
            if len(col_nonnull) < 5:
                continue
            q1 = col_nonnull.quantile(0.25)
            q3 = col_nonnull.quantile(0.75)
            iqr = q3 - q1
            if iqr == 0:
                continue
            lower = q1 - 1.5 * iqr
            upper = q3 + 1.5 * iqr
            cnt = int(((col_nonnull < lower) | (col_nonnull > upper)).sum())
            if cnt > 0:
                outliers[col] = {'count': cnt, 'percentage': float(cnt) / max(1, len(df)) * 100.0}
        if outliers:
            issues['outliers'] = outliers

        return issues

    def suggest_cleaning(self, issues=None, suggestions=None):
        """
        Build suggestions dict: {'ai': <str|null>, 'basic': [<str>, ...]}
        - If Ollama available, attempt a short AI suggestion (best-effort, non-blocking here).
        - Always return basic/local suggestions as fallback.
        """
        suggestions = suggestions or {'ai': None, 'basic': []}
        try:
            if issues is None:
                issues = self._detect_issues()
            # Basic/local suggestions
            if 'duplicates' in issues:
                suggestions['basic'].append(f"Found {issues['duplicates']['total_duplicates']} duplicate rows — consider dropping or reviewing them.")
            if 'missing' in issues:
                cols = sorted(issues['missing'].keys())
                suggestions['basic'].append(f"Missing values detected in: {', '.join(cols[:6])}. Consider imputation or row filtering.")
            if 'wrong_types' in issues:
                cols = sorted(issues['wrong_types'].keys())
                suggestions['basic'].append(f"Columns with mixed types: {', '.join(cols[:6])}. Consider coercing or cleaning values.")
            if 'outliers' in issues:
                cols = sorted(issues['outliers'].keys(), key=lambda c: issues['outliers'][c]['count'], reverse=True)
                suggestions['basic'].append(f"Outliers detected in numeric columns: {', '.join(cols[:6])}. Consider trimming or winsorizing.")
            if not suggestions['basic']:
                suggestions['basic'].append("No major issues detected in sampled data. Consider running summary stats and visual checks.")
        except Exception as e:
            self.logger.warning(f"Building basic suggestions failed: {e}")
            suggestions['basic'].append("Could not compute basic suggestions due to an error.")

        # Try AI-powered suggestion (best-effort)
        if OLLAMA_AVAILABLE:
            try:
                # Build a concise prompt
                summary_lines = []
                for k, v in (issues or {}).items():
                    summary_lines.append(f"{k}: {len(v) if isinstance(v, dict) else v}")
                prompt = "As a senior data analyst, suggest up to 4 concise cleaning steps for this dataset.\n"
                prompt += "Detected issues:\n" + ("\n".join(summary_lines) if summary_lines else "None")
                # call ollama.chat (may raise); keep short
                resp = ollama.chat(model='phi3:mini', messages=[{'role': 'user', 'content': prompt}],
                                   options={'temperature': 0.2, 'num_predict': 80})
                if isinstance(resp, dict):
                    msg = resp.get('message') or {}
                    content = ""
                    if isinstance(msg, dict):
                        content = msg.get('content') or ""
                    elif isinstance(resp.get('content'), str):
                        content = resp.get('content')
                    if content:
                        suggestions['ai'] = content.strip()
                    else:
                        suggestions['ai'] = None
                else:
                    suggestions['ai'] = None
            except Exception as e:
                self.logger.warning(f"AI cleaning suggestion failed: {e}")
                suggestions['ai'] = None

        return suggestions

    def preview(self, action, params):
        """
        Return a preview dict with keys:
         - before: list of records (head 10)
         - after: list of records (head 10)
         - rows_before, rows_after
        """
        temp_df = self.df.copy()
        try:
            if action == "fill_missing":
                col = params.get('col')
                method = params.get('method', 'mean')
                value = params.get('value', 0)
                if method in ('mean', 'median'):
                    temp_df[col] = pd.to_numeric(temp_df[col], errors='coerce')
                    if method == 'mean':
                        val = temp_df[col].mean()
                    else:
                        val = temp_df[col].median()
                    if pd.isna(val):
                        val = 0
                    temp_df[col] = temp_df[col].fillna(val)
                elif method == 'value':
                    temp_df[col] = temp_df[col].fillna(value)
                else:
                    temp_df[col] = temp_df[col].fillna(0)

            elif action == "drop_duplicates":
                temp_df = temp_df.drop_duplicates()

            elif action == "coerce_numeric":
                col = params.get('col')
                temp_df[col] = pd.to_numeric(temp_df[col], errors='coerce')

            elif action == "remove_outliers":
                col = params.get('col')
                if col in temp_df.columns and pd.api.types.is_numeric_dtype(temp_df[col]):
                    col_nonnull = temp_df[col].dropna()
                    if len(col_nonnull) >= 5:
                        q1 = col_nonnull.quantile(0.25)
                        q3 = col_nonnull.quantile(0.75)
                        iqr = q3 - q1
                        if iqr != 0:
                            lower = q1 - 1.5 * iqr
                            upper = q3 + 1.5 * iqr
                            temp_df = temp_df[(temp_df[col] >= lower) & (temp_df[col] <= upper)]

            # prepare preview format
            preview = {
                'before': self.df.head(10).to_dict(orient='records'),
                'after': temp_df.head(10).to_dict(orient='records'),
                'rows_before': len(self.df),
                'rows_after': len(temp_df)
            }
            return preview
        except Exception as e:
            self.logger.error(f"Preview failed for {action}: {e}")
            raise

    def apply_cleaning(self, action, params):
        """
        Apply cleaning action in-place on self.df and save previous state for undo.
        Supported actions: fill_missing, drop_duplicates, coerce_numeric, remove_outliers
        """
        self.history.append(self.df.copy())  # Save for undo
        self.logger.info(f"Applying cleaning: {action} → {params}")
        try:
            if action == "fill_missing":
                col = params.get('col')
                method = params.get('method', 'mean')
                value = params.get('value', 0)
                if method in ('mean', 'median'):
                    self.df[col] = pd.to_numeric(self.df[col], errors='coerce')
                    if method == 'mean':
                        fill_val = self.df[col].mean()
                    else:
                        fill_val = self.df[col].median()
                    if pd.isna(fill_val):
                        fill_val = 0
                    self.df[col] = self.df[col].fillna(fill_val)
                    self.logger.info(f"Filled missing in '{col}' with {method} ({fill_val})")
                elif method == 'value':
                    self.df[col] = self.df[col].fillna(value)
                    self.logger.info(f"Filled missing in '{col}' with value ({value})")
                else:
                    self.df[col] = self.df[col].fillna(0)
                    self.logger.info(f"Filled missing in '{col}' with 0 (fallback)")

            elif action == "drop_duplicates":
                before = len(self.df)
                self.df = self.df.drop_duplicates()
                removed = before - len(self.df)
                self.logger.info(f"Removed {removed} duplicate rows")

            elif action == "coerce_numeric":
                col = params.get('col')
                before_na = int(self.df[col].isna().sum())
                self.df[col] = pd.to_numeric(self.df[col], errors='coerce')
                new_na = int(self.df[col].isna().sum())
                self.logger.info(f"Coerced '{col}' to numeric → created {new_na - before_na} new NaNs")

            elif action == "remove_outliers":
                col = params.get('col')
                if pd.api.types.is_numeric_dtype(self.df[col]):
                    col_nonnull = self.df[col].dropna()
                    q1 = col_nonnull.quantile(0.25)
                    q3 = col_nonnull.quantile(0.75)
                    iqr = q3 - q1
                    if iqr != 0:
                        lower = q1 - 1.5 * iqr
                        upper = q3 + 1.5 * iqr
                        before = len(self.df)
                        self.df = self.df[(self.df[col] >= lower) & (self.df[col] <= upper)]
                        removed = before - len(self.df)
                        self.logger.info(f"Removed {removed} outliers from '{col}'")
            else:
                self.logger.warning(f"Unknown cleaning action: {action}")

            return self.df
        except Exception as e:
            # Rollback on error
            if self.history:
                self.df = self.history.pop()
            self.logger.error(f"Failed to apply cleaning {action}: {e}")
            raise

    def undo(self):
        if self.history:
            self.df = self.history.pop()
            self.logger.info("Undo: reverted last cleaning step")
        else:
            self.logger.info("Undo: no history to revert")
        return self.df

    def get_cleaned_df(self):
        return self.df
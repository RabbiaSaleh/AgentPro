# core/what_if.py
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from utils.helpers import ensure_dir
import os

class WhatIfAnalyzer:
    def __init__(self, df: pd.DataFrame):
        self.original_df = df.copy()
        self.graph_dir = ensure_dir("output/graphs")

    def simulate(self, changes: dict):
        sim_df = self.original_df.copy()
        applied = {}

        for col, pct in changes.items():
            if col in sim_df.columns and pd.api.types.is_numeric_dtype(sim_df[col]):
                sim_df[col] = sim_df[col] * (1 + pct / 100)
                applied[col] = pct

        orig = self.original_df.select_dtypes(include='number').sum()
        sim = sim_df.select_dtypes(include='number').sum()
        delta_pct = ((sim - orig) / orig.replace(0, np.nan) * 100).round(2)

        chart_path = self._generate_chart(orig, sim, applied)
        return sim_df, delta_pct, chart_path, applied

    def _generate_chart(self, orig, sim, applied):
        plt.figure(figsize=(10, 6))
        cols = orig.index[:10]
        x = np.arange(len(cols))
        width = 0.35

        plt.bar(x - width/2, orig[cols], width, label='Original', color='#94a3b8', alpha=0.9)
        plt.bar(x + width/2, sim[cols], width, label='What-If', color='#10b981', alpha=0.9)

        plt.xlabel('Metrics', fontsize=12)
        plt.ylabel('Total Value', fontsize=12)
        plt.title('What-If Scenario Impact', fontsize=16, pad=20)
        plt.xticks(x, cols, rotation=45)
        plt.legend()
        plt.grid(axis='y', alpha=0.3)
        plt.tight_layout()

        scenario = "_".join([f"{k}{v:+.0f}p" for k, v in applied.items()]) or "custom"
        path = f"{self.graph_dir}/whatif_{scenario}.png"
        plt.savefig(path, dpi=200, bbox_inches='tight')
        plt.close()
        return path
#!/usr/bin/env python3
# test_modules.py
import pandas as pd
import pytest
from core.loader import FileLoader
from core.analyzer import DataAnalyzer
from core.nlq import NLQProcessor
from utils.logger import Logger

def create_sample_df():
    data = {
        'date': pd.date_range('2024-01-01', periods=10),
        'sales': [1200, 1350, 1280, 1420, 1550, 1480, 1600, 1520, 1650, 1580],
        'revenue': [8500, 9200, 8900, 9600, 10500, 10100, 11000, 10400, 11200, 10800],
        'region': ['Europe', 'Europe', 'Europe', 'America', 'America', 'America', 'Asia', 'Asia', 'Asia', 'Europe']
    }
    return pd.DataFrame(data)

@pytest.fixture
def sample_df():
    return create_sample_df()

def test_nlq_valid_queries(sample_df):
    proc = NLQProcessor(sample_df)
    queries = [
        "What is the total revenue?",
        "Top 3 regions by sales",
        "Average sales per date"
    ]
    for query in queries:
        code, err = proc.translate_to_pandas(query)
        assert err is None, f"Translation failed for: {query}"
        result, err = proc.execute_safely(code)
        assert err is None, f"Execution failed for: {query}"
        assert result is not None, f"No result for: {query}"

def test_nlq_invalid_query(sample_df):
    proc = NLQProcessor(sample_df)
    code, err = proc.translate_to_pandas("Delete all data")
    assert err is not None, "Unsafe query should fail"

def test_core_analysis():
    df = create_sample_df()
    analyzer = DataAnalyzer(df)
    results = analyzer.analyze()
    assert 'rows' in results['basic_info']
    assert results['basic_info']['rows'] == 10

if __name__ == "__main__":
    pytest.main()
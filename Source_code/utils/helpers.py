# utils/helpers.py
import os
import pandas as pd          # THIS WAS MISSING BEFORE
from datetime import datetime

def ensure_dir(directory):
    if not os.path.exists(directory):
        os.makedirs(directory)
    return directory

def generate_filename(base_name, extension="png"):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{base_name}_{timestamp}.{extension}"

def get_numeric_columns(df):
    return df.select_dtypes(include=['number', 'float64', 'int64']).columns.tolist()

def clean_numeric_data(series):
    return pd.to_numeric(series, errors='coerce').dropna()

def detect_date_columns(df):
    date_cols = []
    for col in df.columns:
        sample = df[col].dropna().head(100)
        if pd.to_datetime(sample, errors='coerce').notnull().all():
            date_cols.append(col)
    return date_cols
# export/exporter.py
import os
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
import pandas as pd
import zipfile
from utils.helpers import ensure_dir


class Exporter:
    def __init__(self):
        self.output_dir = ensure_dir("output/reports")
        self.graph_dir = ensure_dir("output/graphs")
        self.excel_dir = ensure_dir("output/excel")
        self.bundle_dir = ensure_dir("output/bundles")

    def generate_fast_report(self, df: pd.DataFrame, image_paths: list, ai_insights: str):
        timestamp = "latest" 
        pdf_path = os.path.join(self.output_dir, f"Analytica Pro_Report_{timestamp}.pdf")

        doc = SimpleDocTemplate(pdf_path, pagesize=A4, topMargin=inch, bottomMargin=inch)
        styles = getSampleStyleSheet()
        styles.add(ParagraphStyle(name='TitleLarge', fontSize=28, leading=32, alignment=1, textColor=colors.HexColor("#1e40af")))
        styles.add(ParagraphStyle(name='Insight', fontSize=12, leading=18, textColor=colors.HexColor("#1e40af"), leftIndent=20))

        story = []

        story.append(Paragraph("Analytica Pro – AI Data Analysis Report", styles['TitleLarge']))
        story.append(Spacer(1, 20))
        story.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", styles['Normal']))
        story.append(Paragraph(f"Dataset: {df.shape[0]:,} rows × {df.shape[1]} columns", styles['Normal']))
        story.append(Spacer(1, 30))

        if ai_insights and "unavailable" not in ai_insights.lower():
            story.append(Paragraph("<b>AI Business Insights</b>", styles['Heading2']))
            for line in ai_insights.split('\n'):
                if line.strip():
                    story.append(Paragraph(f"• {line.strip()}", styles['Insight']))
            story.append(Spacer(1, 20))

        for img_path in image_paths:
            if os.path.exists(img_path):
                img = Image(img_path, width=6*inch, height=4*inch)
                img.hAlign = 'CENTER'
                story.append(img)
                story.append(Spacer(1, 15))

        doc.build(story)
        return pdf_path

    def export_excel(self, df: pd.DataFrame, analysis_results: dict, filename=None):
        if filename is None:
            timestamp = "latest" 
            filename = os.path.join(self.excel_dir, f"AnalyticaPro_Full_Analysis_{timestamp}.xlsx")

        with pd.ExcelWriter(filename, engine='openpyxl') as writer:
            # Raw Data
            df.to_excel(writer, sheet_name='Raw Data', index=False)

            # Summary Statistics
            if 'statistics' in analysis_results and analysis_results['statistics']:
                stats_df = pd.DataFrame.from_dict(analysis_results['statistics'], orient='index')
                stats_df.to_excel(writer, sheet_name='Summary Stats')

            # Top Insights
            insights = analysis_results.get('ai_insights', 'No AI insights')
            pd.DataFrame([{'AI Insights': insights}]).to_excel(writer, sheet_name='AI Insights', index=False)

            # Data Quality Report
            quality = []
            if 'missing_data' in analysis_results:
                for col, data in analysis_results['missing_data'].items():
                    quality.append({'Issue': 'Missing Values', 'Column': col, 'Count': data['count']})
            if analysis_results.get('duplicates', {}).get('total_duplicates', 0) > 0:
                quality.append({'Issue': 'Duplicates', 'Count': analysis_results['duplicates']['total_duplicates']})
            if quality:
                pd.DataFrame(quality).to_excel(writer, sheet_name='Data Quality', index=False)

        return filename

    def export_cleaned_csv(self, df: pd.DataFrame, filename=None):
        if filename is None:
            timestamp = "latest" 
            filename = os.path.join(self.excel_dir, f"Cleaned_Data_{timestamp}.csv")
        df.to_csv(filename, index=False)
        return filename

    def create_bundle_zip(self, files_list: list, bundle_name=None):
        if bundle_name is None:
            timestamp = "latest" 
            bundle_name = os.path.join(self.bundle_dir, f"AnalyticaPro_Complete_Bundle_{timestamp}.zip")

        with zipfile.ZipFile(bundle_name, 'w', zipfile.ZIP_DEFLATED) as zf:
            for file_path in files_list:
                if os.path.exists(file_path):
                    arcname = os.path.basename(file_path)
                    zf.write(file_path, arcname)
        return bundle_name
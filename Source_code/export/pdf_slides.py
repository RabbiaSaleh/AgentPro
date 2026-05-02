from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, PageBreak, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from datetime import datetime
import os
from utils.logger import Logger
from utils.helpers import ensure_dir

class PDFSlidesGenerator:
    """Generate PDF slideshow presentation"""
    
    def __init__(self, output_dir="output/reports"):
        self.output_dir = ensure_dir(output_dir)
        self.logger = Logger()
        self.styles = getSampleStyleSheet()
        self._setup_custom_styles()
    
    def _setup_custom_styles(self):
        """Setup custom paragraph styles for slides"""
        self.styles.add(ParagraphStyle(
            name='SlideTitle',
            parent=self.styles['Heading1'],
            fontSize=36,
            textColor=colors.HexColor('#2c3e50'),
            spaceAfter=30,
            alignment=TA_CENTER,
            fontName='Helvetica-Bold'
        ))
        
        self.styles.add(ParagraphStyle(
            name='SlideSubtitle',
            parent=self.styles['Normal'],
            fontSize=18,
            textColor=colors.HexColor('#7f8c8d'),
            alignment=TA_CENTER
        ))
        
        self.styles.add(ParagraphStyle(
            name='BulletPoint',
            parent=self.styles['Normal'],
            fontSize=16,
            leftIndent=20,
            spaceAfter=12
        ))
    
    def generate_slides(self, analysis_results, graph_paths, filename=None):
        """Generate slideshow PDF"""
        if filename is None:
            filename = f"AnalyticaPro_Slides_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        
        filepath = os.path.join(self.output_dir, filename)
        
        self.logger.info(f"Generating PDF slides: {filepath}")
        
        doc = SimpleDocTemplate(filepath, pagesize=landscape(letter))
        story = []
        
        story.extend(self._create_title_slide())
        story.append(PageBreak())
        
        story.extend(self._create_overview_slide(analysis_results))
        story.append(PageBreak())
        
        story.extend(self._create_metrics_slide(analysis_results))
        story.append(PageBreak())
        
        story.extend(self._create_graph_slides(graph_paths))
        
        story.extend(self._create_insights_slide())
        
        doc.build(story)
        
        self.logger.info("PDF slides generated successfully")
        return filepath
    
    def _create_title_slide(self):
        """Create title slide"""
        elements = []
        
        elements.append(Spacer(1, 2*inch))
        
        title = Paragraph("AnalyticaPro", self.styles['SlideTitle'])
        elements.append(title)
        elements.append(Spacer(1, 0.2*inch))
        
        subtitle = Paragraph(
            "Data Analysis & Intelligence Report",
            self.styles['SlideSubtitle']
        )
        elements.append(subtitle)
        elements.append(Spacer(1, 0.5*inch))
        
        date_text = Paragraph(
            datetime.now().strftime('%B %d, %Y'),
            self.styles['SlideSubtitle']
        )
        elements.append(date_text)
        
        return elements
    
    def _create_overview_slide(self, results):
        """Create overview slide"""
        elements = []
        
        elements.append(Spacer(1, 0.5*inch))
        elements.append(Paragraph("Dataset Overview", self.styles['SlideTitle']))
        elements.append(Spacer(1, 0.5*inch))
        
        if 'basic_info' in results:
            info = results['basic_info']
            
            bullets = [
                f"<b>Total Records:</b> {info.get('rows', 'N/A'):,}",
                f"<b>Features Analyzed:</b> {info.get('columns', 'N/A')}",
                f"<b>Data Size:</b> {info.get('memory_usage', 0):.2f} MB",
            ]
            
            if 'duplicates' in results:
                bullets.append(f"<b>Unique Records:</b> {results['duplicates'].get('unique_rows', 'N/A'):,}")
            
            for bullet in bullets:
                elements.append(Paragraph(f"• {bullet}", self.styles['BulletPoint']))
        
        return elements
    
    def _create_metrics_slide(self, results):
        """Create key metrics slide"""
        elements = []
        
        elements.append(Spacer(1, 0.5*inch))
        elements.append(Paragraph("Key Metrics", self.styles['SlideTitle']))
        elements.append(Spacer(1, 0.5*inch))
        
        if 'statistics' in results and results['statistics']:
            cols = list(results['statistics'].keys())[:3]
            
            for col in cols:
                stats = results['statistics'][col]
                elements.append(Paragraph(f"<b>{col}</b>", self.styles['BulletPoint']))
                
                metrics_text = f"Mean: {stats.get('mean', 0):.2f} | " \
                              f"Median: {stats.get('median', 0):.2f} | " \
                              f"Std: {stats.get('std', 0):.2f}"
                
                elements.append(Paragraph(metrics_text, self.styles['Normal']))
                elements.append(Spacer(1, 0.2*inch))
        
        return elements
    
    def _create_graph_slides(self, graph_paths):
        """Create slides for each graph"""
        elements = []
        
        if not graph_paths:
            elements.append(PageBreak())
            elements.append(Spacer(1, 1*inch))
            elements.append(Paragraph("No Visualizations Available", self.styles['SlideTitle']))
            elements.append(Spacer(1, 0.5*inch))
            elements.append(Paragraph(
                "No numeric data was available for visualization generation.",
                self.styles['SlideSubtitle']
            ))
        else:
            for i, graph_path in enumerate(graph_paths[:6], 1):
                if os.path.exists(graph_path):
                    elements.append(PageBreak())
                    elements.append(Spacer(1, 0.3*inch))
                    
                    graph_name = os.path.basename(graph_path).replace('_', ' ').replace('.png', '').title()
                    elements.append(Paragraph(graph_name, self.styles['SlideTitle']))
                    elements.append(Spacer(1, 0.3*inch))
                    
                    try:
                        img = Image(graph_path, width=7*inch, height=4.5*inch)
                        elements.append(img)
                    except Exception as e:
                        self.logger.error(f"Error adding graph: {str(e)}")
        
        return elements
    
    def _create_insights_slide(self):
        """Create AI insights slide (placeholder)"""
        elements = []
        
        elements.append(PageBreak())
        elements.append(Spacer(1, 1*inch))
        
        elements.append(Paragraph("AI Insights & Recommendations", self.styles['SlideTitle']))
        elements.append(Spacer(1, 0.5*inch))
        
        placeholder_bullets = [
            "<b>Pattern Analysis:</b> [To be generated by local AI]",
            "<b>Trend Predictions:</b> [To be generated by local AI]",
            "<b>Anomaly Insights:</b> [To be generated by local AI]",
            "<b>Strategic Recommendations:</b> [To be generated by local AI]"
        ]
        
        for bullet in placeholder_bullets:
            elements.append(Paragraph(f"• {bullet}", self.styles['BulletPoint']))
        
        elements.append(Spacer(1, 0.5*inch))
        
        note = Paragraph(
            "<i>Note: This section will be automatically populated after integrating Phi-3-mini local LLM in PyCharm</i>",
            self.styles['Normal']
        )
        elements.append(note)
        
        return elements

import pandas as pd
import PyPDF2
import os
import csv
from pandas.errors import ParserError
from utils.logger import Logger

class FileLoader:
    """Handle loading of multiple file formats"""
    
    def __init__(self):
        self.logger = Logger()
        self.supported_formats = ['.csv', '.xlsx', '.xls', '.txt', '.pdf']
    
    def load_file(self, file_path):
        """Load file based on extension"""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")
        
        file_ext = os.path.splitext(file_path)[1].lower()
        
        if file_ext not in self.supported_formats:
            raise ValueError(f"Unsupported file format: {file_ext}")
        
        self.logger.info(f"Loading file: {file_path}")
        
        if file_ext == '.csv':
            return self._load_csv(file_path)
        elif file_ext in ['.xlsx', '.xls']:
            return self._load_excel(file_path)
        elif file_ext == '.txt':
            return self._load_txt(file_path)
        elif file_ext == '.pdf':
            return self._load_pdf(file_path)
    
    def _load_csv(self, file_path):
        """
        Robust CSV loader with multiple fallbacks:
        1) default engine
        2) python engine with sep=None (auto-detect)
        3) python engine with on_bad_lines='skip' (or error_bad_lines for old pandas)
        4) sniff delimiter with csv.Sniffer and read with detected delimiter
        Returns a DataFrame or raises Exception with helpful message.
        """
        logger = Logger()
        try:
            # Try default fast C engine first
            df = pd.read_csv(file_path)
            logger.info(f"CSV loaded successfully (C engine): {len(df)} rows, {len(df.columns)} columns")
            return df
        except ParserError as e1:
            logger.error(f"Error loading CSV (C engine): {e1}")
            # Try python engine with sep inference
            try:
                df = pd.read_csv(file_path, engine='python', sep=None)
                logger.info(f"CSV loaded successfully (python sep=None): {len(df)} rows, {len(df.columns)} columns")
                return df
            except Exception as e2:
                logger.warning(f"Python engine auto-sep failed: {e2}")
                # Try skipping bad lines (pandas >= 1.3 uses on_bad_lines)
                try:
                    df = pd.read_csv(file_path, engine='python', on_bad_lines='skip', encoding='utf-8')
                    logger.info(f"CSV loaded with on_bad_lines='skip' (utf-8): {len(df)} rows, {len(df.columns)} columns")
                    return df
                except TypeError:
                    # older pandas uses error_bad_lines param
                    try:
                        df = pd.read_csv(file_path, engine='python', error_bad_lines=False, encoding='utf-8')
                        logger.info(f"CSV loaded with error_bad_lines=False (utf-8): {len(df)} rows, {len(df.columns)} columns")
                        return df
                    except Exception as e3:
                        logger.warning(f"Skipping bad lines (utf-8) failed: {e3}")
                except Exception as e4:
                    logger.warning(f"Skipping bad lines (utf-8) failed: {e4}")

                # Try latin-1 encoding variants
                for enc in ('latin-1', 'iso-8859-1'):
                    try:
                        df = pd.read_csv(file_path, engine='python', on_bad_lines='skip', encoding=enc)
                        logger.info(f"CSV loaded with on_bad_lines='skip' (encoding={enc}): {len(df)} rows, {len(df.columns)} columns")
                        return df
                    except Exception:
                        continue

                # Attempt delimiter sniff using csv.Sniffer on a sample
                try:
                    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                        sample = ''.join([next(f) for _ in range(50)])
                        dialect = csv.Sniffer().sniff(sample)
                        delimiter = dialect.delimiter
                    df = pd.read_csv(file_path, sep=delimiter, engine='python', encoding='utf-8', on_bad_lines='skip')
                    logger.info(f"CSV loaded using sniffed delimiter '{delimiter}': {len(df)} rows, {len(df.columns)} columns")
                    return df
                except Exception as e5:
                    logger.warning(f"Delimiter sniffing failed or produced no valid parse: {e5}")

                # As last resort, try reading raw and heuristically repair rows:
                try:
                    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                        lines = f.readlines()
                     # determine target number of fields from header
                        header = lines[0].strip().split(',')
                        target_n = len(header)
                        fixed = []
                        buf = ""
                        for ln in lines:
                            ln_strip = ln.rstrip('\n')
                            parts = ln_strip.split(',')
                            if buf:
                                buf += "\n" + ln_strip
                                parts = buf.split(',')
                            if len(parts) == target_n:
                                fixed.append(buf or ln_strip)
                                buf = ""
                            elif len(parts) < target_n:
                                # accumulate
                                buf = buf + ("\n" if buf else "") + ln_strip
                            else:
                                # too many parts — try to accept the line as-is to avoid data loss
                                fixed.append(ln_strip)
                                buf = ""
                        # write to temp cleaned file and read
                        temp_path = os.path.join(os.path.dirname(file_path), "_tmp_fixed.csv")
                        with open(temp_path, 'w', encoding='utf-8') as tf:
                            tf.write("\n".join(fixed))
                        df = pd.read_csv(temp_path, engine='python', on_bad_lines='skip')
                        try:
                            os.remove(temp_path)
                        except Exception:
                            pass
                        logger.info(f"CSV loaded after heuristic repair: {len(df)} rows, {len(df.columns)} columns")
                        return df
                except Exception as e6:
                    logger.error(f"Heuristic repair failed: {e6}")

        # If reached here, all attempts failed
        raise Exception(f"Failed to load CSV after multiple strategies: {str(e1)}")
    
    def _load_excel(self, file_path):
        """Load Excel file"""
        try:
            df = pd.read_excel(file_path)
            self.logger.info(f"Excel loaded successfully: {df.shape[0]} rows, {df.shape[1]} columns")
            return df
        except Exception as e:
            self.logger.error(f"Error loading Excel: {str(e)}")
            raise Exception(f"Failed to load Excel: {str(e)}")
    
    def _load_txt(self, file_path):
        """Load TXT file (assuming tab or comma separated)"""
        try:
            df = pd.read_csv(file_path, sep='\t')
            if df.shape[1] == 1:
                df = pd.read_csv(file_path, sep=',')
            if df.shape[1] == 1:
                df = pd.read_csv(file_path, sep=';')
            self.logger.info(f"TXT loaded successfully: {df.shape[0]} rows, {df.shape[1]} columns")
            return df
        except Exception as e:
            self.logger.error(f"Error loading TXT: {str(e)}")
            raise Exception(f"Failed to load TXT: {str(e)}")
    
    def _load_pdf(self, file_path):
        """Load PDF file and extract text (basic implementation)"""
        try:
            with open(file_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                text_data = []
                
                for page_num in range(len(pdf_reader.pages)):
                    page = pdf_reader.pages[page_num]
                    text = page.extract_text()
                    text_data.append({
                        'page': page_num + 1,
                        'content': text.strip()
                    })
                
                df = pd.DataFrame(text_data)
                self.logger.info(f"PDF loaded successfully: {len(pdf_reader.pages)} pages")
                return df
        except Exception as e:
            self.logger.error(f"Error loading PDF: {str(e)}")
            raise Exception(f"Failed to load PDF: {str(e)}")
    
    def is_supported(self, file_path):
        """Check if file format is supported"""
        file_ext = os.path.splitext(file_path)[1].lower()
        return file_ext in self.supported_formats

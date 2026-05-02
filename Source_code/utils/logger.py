# utils/logger.py
import logging
import os
from utils.helpers import ensure_dir

class Logger:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(Logger, cls).__new__(cls)
            cls._instance.logger = logging.getLogger("AgentPro")
            cls._instance.logger.setLevel(logging.INFO)

            # Console output
            handler = logging.StreamHandler()
            formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
            handler.setFormatter(formatter)
            cls._instance.logger.addHandler(handler)

            # File output (operations log)
            log_dir = ensure_dir("output")
            file_handler = logging.FileHandler(os.path.join(log_dir, "agentpro_operations.log"))
            file_handler.setLevel(logging.INFO)
            file_handler.setFormatter(formatter)
            cls._instance.logger.addHandler(file_handler)

        return cls._instance

    def info(self, message):
        self.logger.info(message)

    def warning(self, message):
        self.logger.warning(message)

    def error(self, message):
        self.logger.error(message)

    def log_operation(self, operation_type: str, details: str):
        """Log user actions like cleaning, NLQ, etc."""
        self.info(f"OPERATION [{operation_type}] -> {details}")
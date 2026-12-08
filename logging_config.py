import logging
import os
import re

LOG_FILE = 'logs/etl.log'
LOG_FORMAT = '%(asctime)s | %(levelname)s | %(message)s'

# Patterns that must never reach the log (API keys, DB passwords)
_SENSITIVE_PATTERNS = [
    (re.compile(r'(appid=)[^&\s\'")]+', re.IGNORECASE), r'\1***'),
    (re.compile(r'(PWD=)[^;\s]+', re.IGNORECASE), r'\1***'),
    (re.compile(r'(password=)[^;&\s]+', re.IGNORECASE), r'\1***'),
]


class RedactingFilter(logging.Filter):
    """Masks API keys and passwords in every log record (including tracebacks)."""

    def _redact(self, text):
        for pattern, replacement in _SENSITIVE_PATTERNS:
            text = pattern.sub(replacement, text)

        # Also mask the literal secret values from the environment
        for name in ('API_KEY', 'DB_PASSWORD'):
            secret = os.getenv(name)
            if secret:
                text = text.replace(secret, '***')
        return text

    def filter(self, record):
        record.msg = self._redact(record.getMessage())
        record.args = ()

        if record.exc_info:
            formatted = logging.Formatter().formatException(record.exc_info)
            record.exc_text = self._redact(formatted)

        return True


def setup_logging(log_file=LOG_FILE, level=logging.INFO):
    """Configure the root logger once: etl.log + console, with timestamps and levels."""
    os.makedirs(os.path.dirname(log_file) or '.', exist_ok=True) 
    root = logging.getLogger()
    root.setLevel(level)

    # Avoid duplicate handlers if called more than once
    for handler in list(root.handlers):
        root.removeHandler(handler)

    formatter = logging.Formatter(LOG_FORMAT)
    redactor = RedactingFilter()

    file_handler = logging.FileHandler(log_file, mode='a', encoding='utf-8')
    console_handler = logging.StreamHandler()

    for handler in (file_handler, console_handler):
        handler.setFormatter(formatter)
        handler.addFilter(redactor)
        root.addHandler(handler)

    # Keep third-party libraries quiet (urllib3 logs full request URLs incl. the API key)
    logging.getLogger('urllib3').setLevel(logging.WARNING)
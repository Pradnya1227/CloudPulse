import logging
import re

AGENT_TOKEN_PATTERN = re.compile(r"cp_agt_[A-Za-z0-9_-]+")


class TokenRedactingFilter(logging.Filter):
    """Mask any agent Bearer tokens before log records are emitted."""

    def __init__(self, secret_token: str | None = None) -> None:
        super().__init__()
        self._secret_token = secret_token

    def _redact(self, text: str) -> str:
        masked = AGENT_TOKEN_PATTERN.sub("cp_agt_***REDACTED***", text)
        if self._secret_token:
            masked = masked.replace(self._secret_token, "cp_agt_***REDACTED***")
        return masked

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self._redact(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    self._redact(arg) if isinstance(arg, str) else arg for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: (self._redact(v) if isinstance(v, str) else v)
                    for k, v in record.args.items()
                }
        return True


def configure_logging(
    level: str = "INFO",
    secret_token: str | None = None,
) -> logging.Logger:
    """Configure agent logging with token redaction and quiet third-party HTTP logs."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)

    if not root_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
        root_logger.addHandler(handler)

    redactor = TokenRedactingFilter(secret_token=secret_token)
    for handler in root_logger.handlers:
        handler.filters = [f for f in handler.filters if not isinstance(f, TokenRedactingFilter)]
        handler.addFilter(redactor)

    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    return logging.getLogger("cloudpulse_agent")

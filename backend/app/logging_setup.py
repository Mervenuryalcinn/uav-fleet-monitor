import logging
from collections import deque
from datetime import UTC, datetime


class RingBufferHandler(logging.Handler):
    """Son N log kaydını bellekte tutar; /api/system/logs uç noktası buradan okur."""

    def __init__(self, capacity: int = 500) -> None:
        super().__init__()
        self.records: deque[dict] = deque(maxlen=capacity)

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(
            {
                "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
            }
        )


ring_handler = RingBufferHandler()


def setup_logging(level: str = "INFO", log_file: str = "") -> None:
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(level)
    if not any(isinstance(h, RingBufferHandler) for h in root.handlers):
        stream = logging.StreamHandler()
        stream.setFormatter(fmt)
        root.addHandler(stream)
        root.addHandler(ring_handler)
        if log_file:
            fh = logging.FileHandler(log_file)
            fh.setFormatter(fmt)
            root.addHandler(fh)

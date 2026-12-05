import logging
import sys
from datetime import datetime

NET = 15
logging.addLevelName(NET, "NET")

def net(self, message, *args, **kwargs):
    if self.isEnabledFor(NET):
        self._log(NET, message, args, **kwargs)

logging.Logger.net = net

class ColorFormatter(logging.Formatter):
    COLORS = {
        "DEBUG": "\033[90m",
        "NET": "\033[36m",
        "INFO": "\033[94m",
        "WARNING": "\033[93m",
        "ERROR": "\033[91m",
        "CRITICAL": "\033[97;41m"
    }

    RESET = "\033[0m"

    def __init__(self):
        super().__init__()

        self.level_width = max(
            len(name)
            for name in self.COLORS
        )

    def format(self, record):
        level = record.levelname.lower()

        timestamp = datetime.fromtimestamp(
            record.created
        ).strftime("%H:%M:%S")

        label = f"[{level:^{self.level_width}}]"

        color = self.COLORS.get(
            record.levelname, ""
        )

        message = record.getMessage()

        result = (
            f"{color}{label}{self.RESET} "
            f"{timestamp} {message}"
        )

        if record.exc_info:
            result += "\n" + self.formatException(
                record.exc_info
            )

        if record.stack_info:
            result += "\n" + self.formatStack(
                record.stack_info
            )

        return result

handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(ColorFormatter())

logger = logging.getLogger("3L")
logger.setLevel(logging.DEBUG)
logger.addHandler(handler)
logger.propagate = False

if __name__ == "__main__":
    logger.debug("debug")
    logger.net("net")
    logger.info("info")
    logger.warning("warning")
    logger.error("error")
    logger.critical("critical")
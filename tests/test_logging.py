import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger(__name__)

logger.info("Sarah application started")
logger.warning("Sarvam response is taking longer than expected")
logger.error("Sarvam API request failed")
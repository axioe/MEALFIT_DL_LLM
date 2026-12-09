import io
import logging
import unittest

from app import configure_logging


class ServerLoggingTest(unittest.TestCase):
    def setUp(self):
        logger = logging.getLogger('mealfit_ai')
        before = (logger.level, logger.propagate, list(logger.handlers))

        def restore():
            logger.setLevel(before[0])
            logger.propagate = before[1]
            logger.handlers[:] = before[2]

        self.addCleanup(restore)
        logger.handlers[:] = []
        self.logger = logger

    def test_service_info_logs_are_written_once(self):
        configure_logging()
        configure_logging()
        self.assertEqual(1, len(self.logger.handlers))
        output = io.StringIO()
        self.logger.handlers[0].setStream(output)

        logging.getLogger('mealfit_ai.services.receipt_ocr_service').info('ocr_ms=%s', 12)

        self.assertEqual(1, output.getvalue().count('INFO mealfit_ai.services.receipt_ocr_service: ocr_ms=12'))

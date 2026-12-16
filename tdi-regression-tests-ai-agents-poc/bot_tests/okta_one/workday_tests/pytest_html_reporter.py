"""Pytest plugin for enhanced HTML reporting with detailed logs and screenshots."""

import os
import base64
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, List
import pytest


class TestStepLogger:
    """Captures detailed test execution steps and logs."""

    def __init__(self):
        self.current_test = None
        self.test_logs = {}
        self.test_steps = {}
        self.test_screenshots = {}
        self.logger = logging.getLogger('test_reporter')

    def start_test(self, test_name: str):
        """Start tracking a new test."""
        self.current_test = test_name
        self.test_logs[test_name] = []
        self.test_steps[test_name] = []
        self.test_screenshots[test_name] = []
        self.log_step(f"🚀 Test Started: {test_name}", level="INFO")

    def log_step(self, message: str, level: str = "INFO"):
        """Log a test execution step."""
        if not self.current_test:
            return

        timestamp = datetime.now().strftime('%H:%M:%S.%f')[:-3]
        log_entry = {
            'timestamp': timestamp,
            'level': level,
            'message': message
        }

        self.test_logs[self.current_test].append(log_entry)
        self.logger.log(getattr(logging, level), f"[{timestamp}] {message}")

    def add_step(self, step_name: str, status: str = "info", details: str = ""):
        """Add a detailed step with status."""
        if not self.current_test:
            return

        status_icons = {
            'success': '✅',
            'failed': '❌',
            'warning': '⚠️',
            'info': 'ℹ️',
            'waiting': '⏳'
        }

        icon = status_icons.get(status, 'ℹ️')
        step = {
            'name': step_name,
            'status': status,
            'icon': icon,
            'details': details,
            'timestamp': datetime.now().strftime('%H:%M:%S.%f')[:-3]
        }

        self.test_steps[self.current_test].append(step)
        self.log_step(f"{icon} {step_name} {f'- {details}' if details else ''}", level="INFO")

    def add_screenshot(self, screenshot_path: Path, label: str):
        """Register a screenshot for the current test."""
        if not self.current_test:
            return

        self.test_screenshots[self.current_test].append({
            'path': screenshot_path,
            'label': label,
            'timestamp': datetime.now().strftime('%H:%M:%S.%f')[:-3]
        })
        self.log_step(f"📸 Screenshot captured: {label}", level="INFO")

    def end_test(self, status: str, error_message: str = ""):
        """End tracking for current test."""
        if not self.current_test:
            return

        status_icons = {'passed': '✅', 'failed': '❌', 'error': '⚠️', 'skipped': '⏭️'}
        icon = status_icons.get(status, '❓')

        self.log_step(f"{icon} Test {status.upper()}: {self.current_test}", level="INFO")

        if error_message:
            self.log_step(f"Error: {error_message}", level="ERROR")

        self.current_test = None

    def get_test_data(self, test_name: str) -> Dict:
        """Get all collected data for a test."""
        return {
            'logs': self.test_logs.get(test_name, []),
            'steps': self.test_steps.get(test_name, []),
            'screenshots': self.test_screenshots.get(test_name, [])
        }


# Global instance
_step_logger = TestStepLogger()


def get_step_logger() -> TestStepLogger:
    """Get the global step logger instance."""
    return _step_logger


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_setup(item):
    """Hook called before each test setup."""
    test_name = item.nodeid.split("::")[-1]
    _step_logger.start_test(test_name)
    yield


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Hook to capture test results and errors."""
    outcome = yield
    report = outcome.get_result()

    if report.when == "call":
        test_name = item.nodeid.split("::")[-1]
        status = report.outcome

        error_message = ""
        if hasattr(report, 'longrepr') and report.longrepr:
            error_message = str(report.longrepr)

        _step_logger.end_test(status, error_message)

        # Attach test data to item for later use
        setattr(item, 'test_logs', _step_logger.test_logs.get(test_name, []))
        setattr(item, 'test_steps', _step_logger.test_steps.get(test_name, []))
        setattr(item, 'test_screenshots', _step_logger.test_screenshots.get(test_name, []))
        # Note: Screenshot embedding is now handled by conftest.py hook


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    """Configure the plugin."""
    # Set up logging
    log_file = Path("reports") / "detailed_test_logs.log"
    log_file.parent.mkdir(parents=True, exist_ok=True)

    file_handler = logging.FileHandler(log_file, mode='w')
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(
        logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    )

    logger = logging.getLogger('test_reporter')
    logger.setLevel(logging.INFO)
    logger.addHandler(file_handler)

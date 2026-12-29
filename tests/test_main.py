"""Tests for the SINGINT application entry point."""

import unittest
from contextlib import redirect_stdout
from importlib.metadata import version
from io import StringIO

from singint.__main__ import main


class TestMain(unittest.TestCase):
    """Verify application startup behavior."""

    def test_startup_output(self) -> None:
        """Ensure startup displays the application name and version."""
        output = StringIO()

        with redirect_stdout(output):
            main()

        self.assertIn(f"SINGINT v{version('singint')}", output.getvalue())


if __name__ == "__main__":
    unittest.main()
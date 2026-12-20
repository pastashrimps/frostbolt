"""Native boundary tests for the bundled example. Every example uses a new process."""

import json
from pathlib import Path
import subprocess
import sys
import unittest


class Deliveries(unittest.TestCase):
    def deliveries(self, messages):
        output = subprocess.check_output(
            [sys.executable, "-IB", Path(__file__).with_name("dispatch.py")],
            input=json.dumps(messages).encode(),
            timeout=5,
        )
        count = json.loads(output)
        self.assertIs(type(count), int)
        return count

    def test_empty_batch(self):
        self.assertEqual(self.deliveries([]), 0)

    def test_retries_and_namespaces(self):
        self.assertEqual(self.deliveries(["north/7", "south/7", "north/7", "north/8"]), 3)

    def test_retries_in_both_queues(self):
        self.assertEqual(self.deliveries(["north/7", "north/7", "south/7", "south/7"]), 2)


if __name__ == "__main__":
    unittest.main()

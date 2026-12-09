import unittest

from config import runtime_options


class RuntimeConfigurationTests(unittest.TestCase):
    def test_safe_defaults(self):
        self.assertEqual(
            runtime_options({}),
            {"host": "127.0.0.1", "port": 5001, "debug": False},
        )

    def test_host_port_and_debug_are_configurable(self):
        self.assertEqual(
            runtime_options({"HOST": "localhost", "PORT": "8082", "DEBUG": "true"}),
            {"host": "localhost", "port": 8082, "debug": True},
        )

    def test_debug_string_is_parsed_as_boolean(self):
        self.assertFalse(runtime_options({"DEBUG": "false"})["debug"])
        self.assertFalse(runtime_options({"DEBUG": "no"})["debug"])


if __name__ == "__main__":
    unittest.main()

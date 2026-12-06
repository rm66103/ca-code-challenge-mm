from unittest import TestCase

from export import parse_roles


class ParseRolesTests(TestCase):
    def test_parse_roles_reads_administrator(self):
        self.assertEqual(parse_roles('a:1:{s:13:"administrator";b:1;}'), ["administrator"])

    def test_parse_roles_ignores_capabilities_set_false(self):
        capabilities = 'a:2:{s:10:"subscriber";b:1;s:6:"editor";b:0;}'

        self.assertEqual(parse_roles(capabilities), ["subscriber"])

    def test_parse_roles_of_missing_capabilities_is_empty(self):
        self.assertEqual(parse_roles(None), [])

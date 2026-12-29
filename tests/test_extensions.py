import tempfile
import unittest
from pathlib import Path

from repopulse.scanner import count_lines, detect_language


class ExtensionTests(unittest.TestCase):
    def test_mixed_case_extensions(self):
        for name, language in [("README.MD", "Markdown"), ("SCRIPT.PY", "Python"),
                               ("CONFIG.Json", "JSON"), ("other.XYZ", "Unknown")]:
            with self.subTest(name=name):
                self.assertEqual(detect_language(Path(name)), language)

    def test_schema_extensions(self):
        for name, language in [
            ("schema.graphql", "GraphQL"),
            ("query.gql", "GraphQL"),
            ("messages.proto", "Protobuf"),
        ]:
            with self.subTest(name=name):
                self.assertEqual(detect_language(Path(name)), language)
                self.assertEqual(detect_language(Path(name.upper())), language)

    def test_graphql_comments(self):
        with tempfile.TemporaryDirectory() as tmp:
            schema = Path(tmp) / "schema.graphql"
            schema.write_text("  # Root query\ntype Query { id: ID! }\n", encoding="utf-8")
            self.assertEqual(count_lines(schema, "GraphQL"), (2, 1, 0, 1))

    def test_protobuf_comments(self):
        with tempfile.TemporaryDirectory() as tmp:
            proto = Path(tmp) / "messages.proto"
            proto.write_text(
                "// Header\n/* A user\n * record */\nmessage User {}\n", encoding="utf-8"
            )
            self.assertEqual(count_lines(proto, "Protobuf"), (4, 1, 0, 3))

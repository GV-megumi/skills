from __future__ import annotations

import base64
from contextlib import redirect_stderr, redirect_stdout
import importlib.util
from io import StringIO
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch


SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "image_gen.py"
SPEC = importlib.util.spec_from_file_location("gpt_image_self_cli", SCRIPT_PATH)
assert SPEC and SPEC.loader
CLI = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = CLI
SPEC.loader.exec_module(CLI)


PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


class ConfigTests(unittest.TestCase):
    def test_loads_exact_url_and_key_and_strips_trailing_slash(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "gpt-image-self.yaml"
            config_path.write_text(
                '# local test\nurl: "https://images.example.test/v1/"\nkey: \'unit-test-key\'\n',
                encoding="utf-8",
            )

            config = CLI._load_self_config(config_path)

            self.assertEqual(config.url, "https://images.example.test/v1")
            self.assertEqual(config.key, "unit-test-key")

    def test_rejects_missing_unknown_nested_and_invalid_values(self) -> None:
        cases = {
            "missing": 'url: "https://images.example.test/v1"\n',
            "unknown": 'url: "https://images.example.test/v1"\nkey: "x"\ntoken: "y"\n',
            "nested": 'url: "https://images.example.test/v1"\n  key: "x"\n',
            "scheme": 'url: "file:///tmp/api"\nkey: "x"\n',
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            for name, content in cases.items():
                with self.subTest(name=name):
                    path = Path(temp_dir) / f"{name}.yaml"
                    path.write_text(content, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        CLI._load_self_config(path)

    def test_dry_run_does_not_require_config_or_open_client(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            missing = Path(temp_dir) / "missing.yaml"
            output = Path(temp_dir) / "cat.png"
            stdout = StringIO()
            stderr = StringIO()
            argv = [
                str(SCRIPT_PATH),
                "generate",
                "--prompt",
                "一只猫",
                "--out",
                str(output),
                "--dry-run",
            ]
            with (
                patch.object(CLI, "SELF_CONFIG_PATH", missing),
                patch.object(sys, "argv", argv),
                patch.object(CLI, "_create_client", side_effect=AssertionError("client opened")),
                redirect_stdout(stdout),
                redirect_stderr(stderr),
            ):
                result = CLI.main()

            payload = json.loads(stdout.getvalue())
            self.assertEqual(result, 0)
            self.assertEqual(payload["endpoint"], "/v1/images/generations")
            self.assertEqual(payload["model"], "gpt-image-2")
            self.assertIn("一只猫", payload["prompt"])
            self.assertIn("Dry-run only", stderr.getvalue())
            self.assertFalse(output.exists())


class _MockImageHandler(BaseHTTPRequestHandler):
    requests: list[dict[str, object]] = []

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        content_type = self.headers.get("Content-Type", "")
        decoded_body: object
        if content_type.startswith("application/json"):
            decoded_body = json.loads(body.decode("utf-8"))
        else:
            decoded_body = body
        self.__class__.requests.append(
            {
                "path": self.path,
                "authorization": self.headers.get("Authorization"),
                "content_type": content_type,
                "body": decoded_body,
            }
        )
        response = json.dumps(
            {
                "created": 1,
                "data": [{"b64_json": base64.b64encode(PNG_1X1).decode("ascii")}],
            }
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)

    def log_message(self, format: str, *args: object) -> None:
        return


class MockGatewayTests(unittest.TestCase):
    def test_live_generate_uses_yaml_url_and_key_and_writes_image(self) -> None:
        _MockImageHandler.requests = []
        server = ThreadingHTTPServer(("127.0.0.1", 0), _MockImageHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                temp_path = Path(temp_dir)
                secret = "unit-test-secret-do-not-log"
                config_path = temp_path / "gpt-image-self.yaml"
                output_path = temp_path / "cat.png"
                config_path.write_text(
                    f'url: "http://127.0.0.1:{server.server_port}/v1"\nkey: "{secret}"\n',
                    encoding="utf-8",
                )
                stdout = StringIO()
                stderr = StringIO()
                argv = [
                    str(SCRIPT_PATH),
                    "generate",
                    "--prompt",
                    "a sleeping orange cat",
                    "--out",
                    str(output_path),
                ]

                with (
                    patch.object(CLI, "SELF_CONFIG_PATH", config_path),
                    patch.object(sys, "argv", argv),
                    redirect_stdout(stdout),
                    redirect_stderr(stderr),
                ):
                    result = CLI.main()

                self.assertEqual(result, 0)
                self.assertEqual(output_path.read_bytes(), PNG_1X1)
                self.assertEqual(len(_MockImageHandler.requests), 1)
                request = _MockImageHandler.requests[0]
                self.assertEqual(request["path"], "/v1/images/generations")
                self.assertEqual(request["authorization"], f"Bearer {secret}")
                self.assertEqual(request["body"]["model"], "gpt-image-2")
                self.assertIn("a sleeping orange cat", request["body"]["prompt"])
                combined_output = stdout.getvalue() + stderr.getvalue()
                self.assertNotIn(secret, combined_output)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_live_edit_uses_same_yaml_connection_and_multipart_endpoint(self) -> None:
        _MockImageHandler.requests = []
        server = ThreadingHTTPServer(("127.0.0.1", 0), _MockImageHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                temp_path = Path(temp_dir)
                secret = "edit-unit-test-secret"
                config_path = temp_path / "gpt-image-self.yaml"
                input_path = temp_path / "input.png"
                output_path = temp_path / "edit.png"
                config_path.write_text(
                    f'url: "http://127.0.0.1:{server.server_port}/v1"\nkey: "{secret}"\n',
                    encoding="utf-8",
                )
                input_path.write_bytes(PNG_1X1)
                stdout = StringIO()
                stderr = StringIO()
                argv = [
                    str(SCRIPT_PATH),
                    "edit",
                    "--image",
                    str(input_path),
                    "--prompt",
                    "change only the background",
                    "--out",
                    str(output_path),
                ]

                with (
                    patch.object(CLI, "SELF_CONFIG_PATH", config_path),
                    patch.object(sys, "argv", argv),
                    redirect_stdout(stdout),
                    redirect_stderr(stderr),
                ):
                    result = CLI.main()

                self.assertEqual(result, 0)
                self.assertEqual(output_path.read_bytes(), PNG_1X1)
                self.assertEqual(len(_MockImageHandler.requests), 1)
                request = _MockImageHandler.requests[0]
                self.assertEqual(request["path"], "/v1/images/edits")
                self.assertEqual(request["authorization"], f"Bearer {secret}")
                self.assertIn("multipart/form-data", request["content_type"])
                self.assertIn(b"change only the background", request["body"])
                self.assertNotIn(secret, stdout.getvalue() + stderr.getvalue())
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_live_batch_uses_async_client_with_yaml_connection(self) -> None:
        _MockImageHandler.requests = []
        server = ThreadingHTTPServer(("127.0.0.1", 0), _MockImageHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                temp_path = Path(temp_dir)
                secret = "batch-unit-test-secret"
                config_path = temp_path / "gpt-image-self.yaml"
                jobs_path = temp_path / "jobs.jsonl"
                output_dir = temp_path / "batch"
                config_path.write_text(
                    f'url: "http://127.0.0.1:{server.server_port}/v1"\nkey: "{secret}"\n',
                    encoding="utf-8",
                )
                jobs_path.write_text(
                    '{"prompt":"batch cat","out":"batch-cat.png"}\n'
                    '{"prompt":"batch dog","out":"batch-dog.png"}\n'
                    '{"prompt":"batch bird","out":"batch-bird.png"}\n',
                    encoding="utf-8",
                )
                stdout = StringIO()
                stderr = StringIO()
                argv = [
                    str(SCRIPT_PATH),
                    "generate-batch",
                    "--input",
                    str(jobs_path),
                    "--out-dir",
                    str(output_dir),
                    "--concurrency",
                    "1",
                ]

                with (
                    patch.object(CLI, "SELF_CONFIG_PATH", config_path),
                    patch.object(sys, "argv", argv),
                    redirect_stdout(stdout),
                    redirect_stderr(stderr),
                ):
                    result = CLI.main()

                self.assertEqual(result, 0)
                self.assertEqual((output_dir / "batch-cat.png").read_bytes(), PNG_1X1)
                self.assertEqual((output_dir / "batch-dog.png").read_bytes(), PNG_1X1)
                self.assertEqual((output_dir / "batch-bird.png").read_bytes(), PNG_1X1)
                self.assertEqual(len(_MockImageHandler.requests), 3)
                for request in _MockImageHandler.requests:
                    self.assertEqual(request["path"], "/v1/images/generations")
                    self.assertEqual(request["authorization"], f"Bearer {secret}")
                    self.assertEqual(request["body"]["model"], "gpt-image-2")
                self.assertNotIn(secret, stdout.getvalue() + stderr.getvalue())
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()

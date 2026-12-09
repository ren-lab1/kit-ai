"""Offline component and fault-injection tests; no account or external network needed."""

import concurrent.futures
import contextlib
import json
from pathlib import Path
import random
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "client"))
import agent
import activation_config
import codefiles
import commands
import core_client
import corrector_engine
import history_store
import kit_activation_client
import ssh_tunnel
import window_geometry


class Components(unittest.TestCase):
    def test_history_contract(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "history.db"
            self.assertEqual(history_store.history(path), [])
            history_store.save(path, "q1", "a1")
            history_store.save(path, "q2", "a2")
            self.assertEqual(history_store.history(path, 2), [("user", "q2"), ("assistant", "a2")])
            self.assertEqual(len(history_store.history(path)), 4)

    def test_history_stress(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "history.db"
            history_store.history(path)
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(lambda i: history_store.save(path, f"q{i}", f"a{i}"), range(500)))
            rows = history_store.history(path, 1000)
            self.assertEqual(len(rows), 1000)
            self.assertEqual({q for role, q in rows if role == "user"}, {f"q{i}" for i in range(500)})
            for i in range(0, len(rows), 2):
                self.assertEqual(rows[i][0], "user")
                self.assertEqual(rows[i+1], ("assistant", "a"+rows[i][1][1:]))
            with contextlib.closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_markdown_preserves_code_and_escapes(self):
        recorded = []
        def register(name, code):
            recorded.append((name, code))
            return "id"
        text = '<script>alert(1)</script>\n\n```python main.py\nif True:\n    print("x")\n```\n[sources=[1, 2]]'
        result = codefiles.render(text, register, "#fff", "#222")
        self.assertNotIn("<script>", result)
        self.assertIn("&lt;script&gt;", result)
        self.assertEqual(recorded, [("main.py", 'if True:\n    print("x")\n')])
        self.assertNotIn("sources=", result)
        self.assertNotIn('href="javascript:', codefiles.render("[bad](javascript:alert(1))", register, "#fff", "#222"))

    def test_markdown_stress(self):
        text = "# Заголовок\n\n**Текст** и https://example.org/a.\n\n```python\n    print(1)\n```"
        expected = codefiles.render(text, lambda *_: "id", "#fff", "#222")
        for _ in range(1000):
            self.assertEqual(codefiles.render(text, lambda *_: "id", "#fff", "#222"), expected)

    def test_segment_stress(self):
        rng = random.Random(42)
        atoms = ["Привет. ", "  строка\r\n", "\n", "сумма 12 500 рублей. ", "https://example.org/a?x=3 ", "```\nprint(7)\n```\n", "А. С. Пушкин. ", "слово "]
        for _ in range(250):
            text = "".join(rng.choices(atoms, k=rng.randrange(1, 450)))[:10000]
            self.assertEqual("".join(part for part, _ in corrector_engine.sentence_document(text)), text)
        long_text = "https://example.org/" + "a" * 6000 + " конец."
        self.assertEqual("".join(part for part, _ in corrector_engine.sentence_document(long_text)), long_text)

    def test_geometry(self):
        r = (100, 100, 410, 570)
        area = (0, 0, 1920, 1080)
        lo, hi = (340, 430), (680, 900)
        self.assertEqual(window_geometry.resize_bounds(r, (999, 999), (False, False, True, True), lo, hi, area), (100, 100, 680, 900))
        self.assertEqual(window_geometry.resize_bounds(r, (999, 999), (True, True, False, False), lo, hi, area), (170, 240, 340, 430))

    def test_command_routing(self):
        self.assertEqual(commands.command("Кить, пожалуйста, ложись!")[0], "lie")
        self.assertIsNone(commands.command("Я хочу обсудить сон"))
        for text, expected in [("открой блокнот", "app"), ("прочитай PDF", "document"), ("найди новости", "search"), ("посмотри на экран", "screen"), ("привет", "chat")]:
            self.assertEqual(agent.route(text), expected)

    def test_document_plain_text(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "demo.txt"
            path.write_text("Пример", encoding="utf-8-sig")
            self.assertEqual(agent.read_doc(path), "Пример")
            path.write_text("a" * 12000)
            self.assertIn("[Документ представлен частично.]", agent.read_doc(path))
            path.write_text("   ")
            with self.assertRaises(ValueError):
                agent.read_doc(path)

    def test_document_office(self):
        from docx import Document
        from openpyxl import Workbook
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "demo.docx"
            doc = Document()
            doc.add_paragraph("Проверка Word")
            doc.save(path)
            self.assertIn("Проверка Word", agent.read_doc(path))
            path = Path(d) / "demo.xlsx"
            wb = Workbook()
            wb.active.append(["Сумма", 12500])
            wb.save(path)
            wb.close()
            self.assertIn("Сумма | 12500", agent.read_doc(path))

    def test_document_pdf_text_and_blank(self):
        from pypdf import PdfWriter
        from pypdf.generic import (
            DecodedStreamObject, DictionaryObject, NameObject,
        )
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "demo.pdf"
            writer = PdfWriter()
            page = writer.add_blank_page(width=200, height=200)
            font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                     NameObject("/Subtype"): NameObject("/Type1"),
                                     NameObject("/BaseFont"): NameObject("/Helvetica")})
            page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
            stream = DecodedStreamObject()
            stream.set_data(b"BT /F1 12 Tf 10 100 Td (Kit PDF test) Tj ET")
            page[NameObject("/Contents")] = stream
            with path.open("wb") as f:
                writer.write(f)
            self.assertIn("Kit PDF test", agent.read_doc(path))
            writer = PdfWriter()
            writer.add_blank_page(width=200, height=200)
            with path.open("wb") as f:
                writer.write(f)
            with self.assertRaises(ValueError):
                agent.read_doc(path)

    def test_no_owner_fallback(self):
        with patch.object(core_client, "_participant_token", None), patch.object(ssh_tunnel, "_participant", None):
            with self.assertRaises(RuntimeError):
                core_client._token()
            with self.assertRaises(RuntimeError):
                ssh_tunnel.ensure_connected(timeout=0)
            with self.assertRaises(RuntimeError):
                ssh_tunnel.start()

    def test_core_transport(self):
        # Fake response; this never opens a socket or starts SSH.
        connection = Mock()
        connection.getresponse.return_value.status = 200
        connection.getresponse.return_value.read.return_value = b'{"answer":"ok"}'
        with patch.object(core_client, "_participant_token", "synthetic-test-token"), patch.object(ssh_tunnel, "LOCAL_PORT", 8769), patch.object(ssh_tunnel, "ensure_connected"), patch.object(core_client.http.client, "HTTPConnection", return_value=connection) as mock:
            self.assertEqual(core_client.chat([{"role":"user","content":"test"}]), "ok")
            mock.assert_called_once_with("127.0.0.1", 8769, timeout=180)
            method, path, body, headers = connection.request.call_args.args
            self.assertEqual((method, path), ("POST", "/v1/chat"))
            self.assertEqual(headers["Authorization"], "Bearer synthetic-test-token")
            self.assertEqual(json.loads(body)["messages"][0]["content"], "test")
            connection.close.assert_called_once()

    def test_core_fault_no_retry(self):
        connection = Mock()
        connection.request.side_effect = TimeoutError
        with patch.object(core_client, "_participant_token", "synthetic"), patch.object(ssh_tunnel, "LOCAL_PORT", 8769), patch.object(ssh_tunnel, "ensure_connected"), patch.object(core_client.http.client, "HTTPConnection", return_value=connection):
            with self.assertRaisesRegex(RuntimeError, "Запрос мог быть обработан"):
                core_client.chat([])
            self.assertEqual(connection.request.call_count, 1)
            connection.close.assert_called_once()

    def test_core_rejects_bad_response(self):
        with patch.object(core_client, "_participant_token", "synthetic"), patch.object(ssh_tunnel, "LOCAL_PORT", 8769), patch.object(ssh_tunnel, "ensure_connected"):
            for status, data in [(302, b""), (401, b""), (200, b"not json"), (200, b'[]'), (200, b'{"answer":7}'), (200, b'{"answer":""}'), (200, b"x" * (4*1024*1024+1))]:
                with self.subTest(status=status, size=len(data)):
                    connection = Mock()
                    connection.getresponse.return_value.status = status
                    connection.getresponse.return_value.read.return_value = data
                    with patch.object(core_client.http.client, "HTTPConnection", return_value=connection):
                        with self.assertRaises(RuntimeError):
                            core_client.chat([])
                    connection.request.assert_called_once()
                    connection.close.assert_called_once()

    def test_core_loopback_load(self):
        # Real HTTP transport, synthetic endpoint. No live Core or model involved.
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from threading import Thread

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                if self.path != "/v1/chat" or self.headers.get("Authorization") != "Bearer synthetic":
                    self.send_error(401)
                    return
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                body = json.dumps({"answer": payload["messages"][0]["content"]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        class Server(ThreadingHTTPServer):
            request_queue_size = 32

        with Server(("127.0.0.1", 0), Handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with patch.object(core_client, "_participant_token", "synthetic"), patch.object(ssh_tunnel, "LOCAL_PORT", server.server_port), patch.object(ssh_tunnel, "ensure_connected"):
                    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                        answers = list(pool.map(lambda i: core_client.chat([{"role":"user","content":str(i)}]), range(100)))
                    self.assertEqual(answers, list(map(str, range(100))))
            finally:
                server.shutdown()
                thread.join(timeout=3)

    def test_tls_verification_required(self):
        import ssl
        with self.assertRaises(ValueError):
            kit_activation_client.ActivationClient("127.0.0.1", context=ssl._create_unverified_context())

    def test_config_fails_closed(self):
        import hashlib
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        key = Ed25519PrivateKey.generate().public_key().public_bytes(
            serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH
        ).decode("ascii")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "kit_activation_config.json"
            docs = path.with_name("kit_activation_documents.md")
            docs.write_text("Тестовая редакция", encoding="utf-8")
            settings = {"mode":"staging", "host":"127.0.0.1", "ssh_host_public_key":key,
                        "documents_sha256":hashlib.sha256(docs.read_bytes()).hexdigest(),
                        "terms_version":"test-1", "local_port":8769, "ssh_port":2238,
                        "core_port":8769, "https_tunnel_port":9443}
            path.write_text(json.dumps(settings))
            self.assertEqual(activation_config.open_config(path)[0], settings)
            for change in ({"mode":"release"}, {"local_port":True}, {"host":"not-an-ip"},
                           {"ssh_host_public_key":"invalid"}, {"documents_sha256":"bad"},
                           {"mode":"unconfigured"}, {"terms_version":""}):
                path.write_text(json.dumps({**settings, **change}))
                with self.assertRaises(ValueError):
                    activation_config.open_config(path)

    def test_activation_signature(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        import base64
        private_key = Ed25519PrivateKey.generate()
        api = kit_activation_client.ActivationClient("127.0.0.1")
        with patch.object(api, "request", side_effect=[(200, {"challenge":"nonce", "terms_version":"test"}), (201, {"account_id":"test-account", "token":"synthetic"})]) as mock:
            self.assertEqual(api.register(private_key, "Test", "test@example.test", "test"), (201, "test-account", "synthetic"))
            payload = mock.call_args.args[1]
            msg = "kit-activate-v1:" + json.dumps(["nonce", "Test", "test@example.test"], ensure_ascii=False, separators=(",", ":"))
            private_key.public_key().verify(base64.urlsafe_b64decode(payload["signature"]), msg.encode())


if __name__ == "__main__":
    unittest.main()

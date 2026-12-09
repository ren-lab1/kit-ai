"""Kit enrollment transport and disposable Windows smoke test."""
import base64
import http.client
import ipaddress
import json
import socket
import ssl

import certifi
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

REPLY_LIMIT = 8192


class ActivationError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class TunnelHTTPSConnection(http.client.HTTPSConnection):
    """Use a local SSH forward while checking the certificate of the real host."""

    def __init__(self, host, local_port, *, context):
        super().__init__(host, 443, timeout=12, context=context)
        self.local_port = local_port

    def connect(self):
        raw = socket.create_connection(("127.0.0.1", self.local_port), timeout=self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


class ActivationClient:
    def __init__(self, host, *, tunnel_port=None, context=None):
        self.host = str(ipaddress.IPv4Address(host))
        self.tunnel_port = tunnel_port
        self.context = context or ssl.create_default_context(cafile=certifi.where())
        if not self.context.check_hostname or self.context.verify_mode != ssl.CERT_REQUIRED:
            raise ValueError("Certificate and host verification are required")

    def request(self, path, payload, expected, *, token=None):
        if self.tunnel_port is None:
            connection = http.client.HTTPSConnection(
                self.host, 443, timeout=12, context=self.context
            )
        else:
            connection = TunnelHTTPSConnection(self.host, self.tunnel_port, context=self.context)
        try:
            if token is None:
                body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                connection.request("POST", path, body, {"Content-Type": "application/json"})
            else:
                connection.request("GET", path, headers={"Authorization": "Bearer " + token})
            response = connection.getresponse()
            if response.headers.get_content_type() != "application/json":
                raise ActivationError(f"http_{response.status}")
            raw = response.read(REPLY_LIMIT + 1)
            if len(raw) > REPLY_LIMIT:
                raise ActivationError("invalid_response")
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ActivationError("invalid_response")
            if response.status not in expected:
                raise ActivationError(str(data.get("error", f"http_{response.status}")))
            return response.status, data
        except ssl.SSLCertVerificationError:
            raise
        except (ValueError, http.client.HTTPException) as exc:
            raise ActivationError("invalid_response") from exc
        finally:
            connection.close()

    def status(self, token):
        _, result = self.request("/v1/activation/status", None, {200}, token=token)
        return result

    def register(self, private_key, name, email, accepted_version):
        """Call only after explicit acceptance of the supplied document version."""
        if not accepted_version:
            raise ActivationError("terms_not_accepted")
        name, email = name.strip(), email.strip()
        public = private_key.public_key().public_bytes(
            serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH
        ).decode("ascii")
        _, response = self.request(
            "/v1/activation/challenge", {"public_key": public}, {200}
        )
        if response.get("terms_version") != accepted_version:
            raise ActivationError("terms_changed")
        challenge = response.get("challenge")
        if not isinstance(challenge, str) or not 1 <= len(challenge) <= 512:
            raise ActivationError("invalid_response")
        signed = "kit-activate-v1:" + json.dumps(
            [challenge, name, email], ensure_ascii=False, separators=(",", ":")
        )
        signature = base64.urlsafe_b64encode(private_key.sign(signed.encode("utf-8"))).decode()
        status, result = self.request("/v1/activation", {
            "public_key": public, "challenge": challenge, "terms_version": accepted_version,
            "accepted": True, "signature": signature, "name": name, "email": email
        }, {200, 201})
        account_id, token = result.get("account_id"), result.get("token")
        if not isinstance(account_id, str) or not isinstance(token, str):
            raise ActivationError("invalid_response")
        return status, account_id, token



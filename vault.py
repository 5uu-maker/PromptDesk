"""Authenticated single-file envelopes. No persistent key storage."""

import os
import hashlib
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag

MAGIC = b"PD3\x00"


def derive(password, salt):
    if not password:
        raise ValueError("加密提示词库需要密码。")
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf8"), salt, 600000, 32)


class Vault:
    def __init__(self, password=None):
        self.password = password
        self.salt = os.urandom(16)
        self.key = derive(password, self.salt) if password else None

    def seal(self, data):
        if not self.key:
            return data
        nonce = os.urandom(12)
        header = MAGIC + self.salt + nonce
        return header + AESGCM(self.key).encrypt(nonce, data, header)

    def open(self, raw):
        if not raw.startswith(MAGIC):
            return raw
        if len(raw) < 48:
            raise ValueError("加密文件不完整。")
        key = (
            self.key
            if raw[4:20] == self.salt and self.key
            else derive(self.password, raw[4:20])
        )
        try:
            return AESGCM(key).decrypt(raw[20:32], raw[32:], raw[:32])
        except InvalidTag:
            raise ValueError("密码错误或文件已损坏。") from None

#!/usr/bin/env python3
"""Lock or unlock the trade log (data/trades.csv <-> data/trades.enc.json).
AES-256-GCM, key from PBKDF2-SHA256 (600000 rounds) with a random salt. The password is read from the
environment variable PW and is never written anywhere. The page decrypts in the browser with WebCrypto.
  PW='...' python3 lock_trades.py encrypt  trades.csv  trades.enc.json
  PW='...' python3 lock_trades.py decrypt  trades.enc.json  trades.csv
After encrypting, delete the plain CSV from the repo (keep a private copy outside it).
"""
import sys, os, json, base64, hashlib
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
ITER = 600000
b64 = lambda b: base64.b64encode(b).decode()
def key(pw, salt, it): return hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, it, 32)
def main():
    mode, src, dst = sys.argv[1:4]
    pw = os.environ.get("PW", "")
    if len(pw) < 12: sys.exit("PW is missing or shorter than 12 characters")
    if mode == "encrypt":
        salt, iv = os.urandom(16), os.urandom(12)
        ct = AESGCM(key(pw, salt, ITER)).encrypt(iv, open(src, "rb").read(), b"veps-trades-v1")
        json.dump(dict(v=1, kdf="PBKDF2-SHA256", iter=ITER, salt=b64(salt), iv=b64(iv), ct=b64(ct)), open(dst, "w"))
        print("encrypted", src, "->", dst)
    elif mode == "decrypt":
        j = json.load(open(src))
        pt = AESGCM(key(pw, base64.b64decode(j["salt"]), j["iter"])).decrypt(base64.b64decode(j["iv"]), base64.b64decode(j["ct"]), b"veps-trades-v1")
        open(dst, "wb").write(pt); print("decrypted", src, "->", dst)
    else: sys.exit("mode must be encrypt or decrypt")
main()

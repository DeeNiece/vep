# Locked trade log
The trade log is not in the repo as plain text. data/trades.enc.json holds it encrypted (AES-256-GCM, key from the password with PBKDF2-SHA256, 600000 rounds). The Trades tab shows a password box and decrypts in the browser; nothing is sent anywhere. The password is not stored in the repo, in the scheduled task or in any note.

Add or change trades:
1. PW='<password>' python3 -I tools/lock_trades/lock_trades.py decrypt data/trades.enc.json /tmp/trades.csv
2. Edit /tmp/trades.csv (same columns as the header row).
3. PW='<password>' python3 -I tools/lock_trades/lock_trades.py encrypt /tmp/trades.csv data/trades.enc.json
4. Delete /tmp/trades.csv, commit data/trades.enc.json, push. Never commit a plain trades.csv.

Change the password: decrypt with the old one, encrypt with the new one, commit. The nightly task does not touch this file and does not need the password.
Limits: older commits still hold the plain trade log until the history is rewritten. The ciphertext is public, so the password must be long and unique. A lost password cannot be recovered.

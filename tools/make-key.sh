#!/bin/bash
# Run once, in Git Bash:  bash tools/make-key.sh
# Creates the key that signs updates. The app installs only updates signed with this key.
set -euo pipefail
cd "$(dirname "$0")/.."
KEY="$HOME/killswitch-update-key.pem"
if [ -s project/update-key.txt ] && [ ! -f "$KEY" ]; then
    echo "project/update-key.txt already holds a key, but $KEY is missing."
    echo "A new key would stop all installed copies from accepting updates. Nothing was changed."
    exit 1
fi
if [ ! -f "$KEY" ]; then
    (umask 077; openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out "$KEY" 2>/dev/null)
fi
openssl rsa -in "$KEY" -noout -modulus 2>/dev/null | sed 's/^Modulus=//' | tr -d '\r\n' > project/update-key.txt
echo "Public key:  project/update-key.txt   (commit this file)"
echo "Private key: $KEY"
echo
echo "1. On GitHub open Settings > Secrets and variables > Actions > New repository secret."
echo "   Name: UPDATE_KEY    Value: the whole text of the private key file."
echo "2. Keep a backup of the private key offline. Never commit it, never send it to anyone."

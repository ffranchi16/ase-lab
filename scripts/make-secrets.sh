#!/usr/bin/env sh
# Creates everything the stack needs to be protected, in ./secrets (never committed):
#   <service>.crt / <service>.key   a self-signed certificate and its private key, one pair per service
#   ca-bundle.pem                   all the certificates together: who we trust (used to verify the peers)
#   redis_password                  the password of the database
#   data_key                        the key used to encrypt the data before it reaches the database
# Run it once: sh scripts/make-secrets.sh
set -eu

SERVICES="${SERVICES:-gateway calc string history db}"
OUT="${OUT:-secrets}"
mkdir -p "$OUT"
umask 077

LOG="$(mktemp)"   # openssl prints a progress bar: show it only if something goes wrong
for s in $SERVICES; do
  openssl req -x509 -newkey rsa:2048 -nodes \
    -keyout "$OUT/$s.key" -out "$OUT/$s.crt" -days 365 \
    -subj "/CN=$s" \
    -addext "subjectAltName=DNS:$s,DNS:localhost,IP:127.0.0.1" 2>"$LOG" || { cat "$LOG" >&2; exit 1; }
done
rm -f "$LOG"

cat "$OUT"/*.crt > "$OUT/ca-bundle.pem"   # all the certificates in one file: who we trust

openssl rand -hex 24 > "$OUT/redis_password"
# 32 random bytes, base64 url-safe: the format of a Fernet key
openssl rand -base64 32 | tr '+/' '-_' > "$OUT/data_key"

# The containers run as a non-root user (uid 10001) and read these files through Docker secrets,
# so the files must be readable by that user. Acceptable on a development machine, because
# secrets/ is ignored by git; in production a secret store sets owner and mode.
chmod 644 "$OUT"/*
echo "Created in ./$OUT: $(ls "$OUT" | wc -l) files"

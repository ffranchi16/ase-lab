#!/usr/bin/env sh
# Creates everything the stack needs to be protected, in ./secrets (never committed):
#   <service>.crt / <service>.key   a self-signed certificate and its private key, one pair per service
#   ca-bundle.pem                   all the certificates together: who we trust (used to verify the peers)
#   redis_password                  the password of the history database
#   auth_db_password                the password of the users database (a different one)
#   data_key                        the key used to encrypt the data before it reaches the history database
#   jwt_private.pem                 the key that SIGNS the tokens: only the auth service gets it
#   jwt_public.pem                  the key that CHECKS the tokens: gateway, calc and string get it
#   test_token_*                    tokens signed with the private key, for the component tests (see below)
# Run it once: sh scripts/make-secrets.sh
set -eu

SERVICES="${SERVICES:-gateway calc string history db auth auth-db}"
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
openssl rand -hex 24 > "$OUT/auth_db_password"
# 32 random bytes, base64 url-safe: the format of a Fernet key
openssl rand -base64 32 | tr '+/' '-_' > "$OUT/data_key"

# The pair of keys of the tokens (RSA 2048, signature RS256): whoever has the private key can make tokens.
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$OUT/jwt_private.pem" 2>/dev/null
openssl pkey -in "$OUT/jwt_private.pem" -pubout -out "$OUT/jwt_public.pem"

# Tokens for the component tests, where `auth` is not running. A JWT is  base64url(header).base64url(payload).signature
# and the signature is an RSA-SHA256 signature of the first two parts: openssl is enough to make one.
b64url() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }
make_token() {   # $1 = roles (JSON array), $2 = seconds from now to the expiry (negative: already expired)
  now=$(date +%s)
  header=$(printf '%s' '{"alg":"RS256","typ":"JWT"}' | b64url)
  payload=$(printf '{"iss":"ase-auth","aud":"ase-api","sub":"test","iat":%s,"exp":%s,"roles":%s}' "$now" "$((now + $2))" "$1" | b64url)
  signature=$(printf '%s.%s' "$header" "$payload" | openssl dgst -sha256 -sign "$OUT/jwt_private.pem" | b64url)
  printf '%s.%s.%s' "$header" "$payload" "$signature"
}
make_token '["Math_user"]' 86400 > "$OUT/test_token_math"
make_token '["Text_user"]' 86400 > "$OUT/test_token_text"
make_token '["All_user"]' 86400 > "$OUT/test_token_all"
make_token '["All_user"]' -3600 > "$OUT/test_token_expired"

# The containers run as a non-root user (uid 10001) and read these files through Docker secrets,
# so the files must be readable by that user. Acceptable on a development machine, because
# secrets/ is ignored by git; in production a secret store sets owner and mode.
chmod 644 "$OUT"/*
echo "Created in ./$OUT: $(ls "$OUT" | wc -l) files"

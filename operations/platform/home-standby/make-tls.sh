#!/bin/sh
# In CT 160: a private CA that only the standby's own containers trust, and one certificate for the names in compose.yaml.
set -eu
umask 077
d=/etc/home-standby/tls
mkdir -p "$d"
cd "$d"
names=$(sed -n 's/^ *- \([a-z0-9-]*\.up\.railway\.app\)$/\1/p' /opt/home-standby/compose.yaml)
openssl req -x509 -newkey rsa:3072 -nodes -days 3650 -subj "/CN=home-standby CA" \
  -addext "keyUsage=critical,keyCertSign,cRLSign" -keyout ca.key -out ca.pem 2>/dev/null
openssl req -newkey rsa:2048 -nodes -subj "/CN=home-standby" -keyout server.key -out server.csr 2>/dev/null
{
  echo "basicConstraints=critical,CA:FALSE"
  echo "extendedKeyUsage=serverAuth"
  echo "authorityKeyIdentifier=keyid"
  echo "subjectAltName=$(for n in $names; do printf 'DNS:%s,' "$n"; done | sed 's/,$//')"
} > ext
openssl x509 -req -in server.csr -CA ca.pem -CAkey ca.key -CAcreateserial -days 3650 -extfile ext -out server.pem 2>/dev/null
cat /etc/ssl/certs/ca-certificates.crt ca.pem > bundle.pem
rm -f server.csr ext ca.key # nothing else can be signed with this CA
chmod 755 /etc/home-standby "$d"
chmod 644 ca.pem bundle.pem server.pem
echo "certificate for $(echo "$names" | wc -l) names"

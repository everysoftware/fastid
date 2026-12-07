#!/bin/sh
set -eu
umask 077
command -v openssl >/dev/null
mkdir -p certs
# Never replace existing credentials or signing keys on upgrades.
if [ ! -e .env ]; then
    cp .env.example .env
    postgres_password=$(openssl rand -hex 24)
    redis_password=$(openssl rand -hex 24)
    admin_password=$(openssl rand -hex 24)
    sed -e "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$postgres_password/" \
        -e "s/^REDIS_PASSWORD=.*/REDIS_PASSWORD=$redis_password/" \
        -e "s/^FASTID_ADMIN_PASSWORD=.*/FASTID_ADMIN_PASSWORD=$admin_password/" \
        .env.example > .env
fi
[ -e certs/secret.key ] || openssl rand -hex 32 > certs/secret.key
[ -e certs/jwt-private.pem ] || openssl genrsa -out certs/jwt-private.pem 2048
[ -e certs/jwt-public.pem ] || openssl rsa -in certs/jwt-private.pem -pubout -out certs/jwt-public.pem
chmod 600 .env certs/*
printf '%s\n' 'Credentials: .env. Review FASTID_PUBLIC_URL and email settings before starting.'

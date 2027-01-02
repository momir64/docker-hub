#!/bin/sh
# Fills the config template from the environment, the values must not contain "|", "&", "\" or quotes
set -eu

sed \
    -e "s|\${REGISTRY_TOKEN_REALM}|${REGISTRY_TOKEN_REALM}|" \
    -e "s|\${REGISTRY_TOKEN_SERVICE}|${REGISTRY_TOKEN_SERVICE}|" \
    -e "s|\${REGISTRY_TOKEN_ISSUER}|${REGISTRY_TOKEN_ISSUER}|" \
    -e "s|\${REGISTRY_EVENTS_TOKEN}|${REGISTRY_EVENTS_TOKEN}|" \
    /template/config.yml > /etc/distribution/config.yml

exec registry serve /etc/distribution/config.yml

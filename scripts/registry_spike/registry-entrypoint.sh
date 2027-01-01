#!/bin/sh
# Fills the config template from the environment. The values must not contain "|", "&" or "\".
set -eu
sed \
  -e "s|\${REGISTRY_TOKEN_REALM}|${REGISTRY_TOKEN_REALM}|" \
  -e "s|\${REGISTRY_TOKEN_SERVICE}|${REGISTRY_TOKEN_SERVICE}|" \
  -e "s|\${REGISTRY_TOKEN_ISSUER}|${REGISTRY_TOKEN_ISSUER}|" \
  -e "s|\${REGISTRY_EVENTS_TOKEN}|${REGISTRY_EVENTS_TOKEN}|" \
  /spike/registry-config.yml > /tmp/config.yml
exec /bin/registry serve /tmp/config.yml

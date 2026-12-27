#!/bin/sh
# Drives the real Docker CLI against the running spike: rows 1 to 6 of spec 6.5.
# Uses a temporary DOCKER_CONFIG, so the saved logins of the user stay untouched.
#   sh scripts/registry_spike/check_cli.sh
HOST=${1:-localhost:8080}
DOCKER_HOST=${DOCKER_HOST:-$(docker context inspect --format '{{.Endpoints.docker.Host}}')}
PLUGINS=${DOCKER_CONFIG:-$HOME/.docker}/cli-plugins
DOCKER_CONFIG=$(mktemp -d)
# With an empty config the CLI picks the credential store of the OS (macOS Keychain, Windows Credential
# Manager) by itself. A dummy entry keeps the logins in this folder.
# The plugins (buildx) are used from their own folder: a symlink would be a full copy in Git Bash.
if command -v cygpath >/dev/null 2>&1; then PLUGINS=$(cygpath -m "$PLUGINS"); fi
printf '{"auths":{"spike.invalid":{}},"cliPluginsExtraDirs":["%s"]}' "$PLUGINS" > "$DOCKER_CONFIG/config.json"
export DOCKER_HOST DOCKER_CONFIG
trap 'rm -rf "$DOCKER_CONFIG"' EXIT
FAILED=0

# check <ok|fail> <description> <command...>
check() {
  expected=$1 description=$2
  shift 2
  if output=$("$@" 2>&1); then actual=ok; else actual=fail; fi
  if [ "$actual" = "$expected" ]; then result=PASS; else result=FAIL FAILED=1; fi
  printf '%s | %s | expected %s\n' "$result" "$description" "$expected"
  if [ "$actual" = fail ] || [ "$result" = FAIL ]; then printf '%s\n' "$output" | tail -n 4 | sed 's/^/       /'; fi
}
login() { printf '%s' "$2" | docker login "$HOST" -u "$1" --password-stdin; }
# Removes the local copy first, so the registry is really asked.
pull() { docker image rm -f "$1" >/dev/null 2>&1; docker pull "$1"; }

docker version --format 'client {{.Client.Version}} {{.Client.Os}}/{{.Client.Arch}}, server {{.Server.Version}} {{.Server.Os}}/{{.Server.Arch}}'
docker info --format 'system {{.OperatingSystem}}, storage driver {{.Driver}} {{.DriverStatus}}'

docker pull -q busybox:1.37 >/dev/null && docker pull -q hello-world >/dev/null || exit 1
for name in alice/app:v1 alice/private:v1 alice/unknown:v1 official:v1; do docker tag busybox:1.37 "$HOST/$name"; done
docker tag hello-world "$HOST/alice/app:v2"
docker tag hello-world "$HOST/alice/app:forbidden"
docker tag hello-world "$HOST/official:forbidden"

# Denied pushes use a tag that never exists: when the tag already has the same digest, the CLI uploads
# nothing and reports success even without WRITE.
check fail "1 login, wrong password" login alice wrong
check fail "3 push without login" docker push "$HOST/alice/app:forbidden"
check ok   "1 login alice" login alice alice-pass
check ok   "3 push own repository" docker push "$HOST/alice/app:v1"
check ok   "3 push the same tag again" docker push "$HOST/alice/app:v1"
check ok   "3 push a second tag" docker push "$HOST/alice/app:v2"
check ok   "3 push private repository" docker push "$HOST/alice/private:v1"
check fail "3 push unknown repository" docker push "$HOST/alice/unknown:v1"
check fail "5 push official as a normal user" docker push "$HOST/official:forbidden"
check ok   "4 pull private repository" pull "$HOST/alice/private:v1"
DIGEST=$(docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$HOST/alice/private:v1" | grep alice/private | head -n 1)
check ok   "4 pull by digest $DIGEST" docker pull "$DIGEST"

check ok   "1 login bob" login bob bob-pass
check fail "3 push without WRITE" docker push "$HOST/alice/app:forbidden"
check fail "4 pull private without READ" pull "$HOST/alice/private:v1"

check ok   "1 login admin" login admin admin-pass
check ok   "5 push official as admin" docker push "$HOST/official:v1"

check ok   "2 logout" docker logout "$HOST"
check ok   "4 anonymous pull public" pull "$HOST/alice/app:v1"
check ok   "5 anonymous pull official" pull "$HOST/official:v1"
check fail "4 anonymous pull private" pull "$HOST/alice/private:v1"

if docker buildx version >/dev/null 2>&1; then
  login alice alice-pass >/dev/null 2>&1
  printf 'FROM busybox:1.37\nLABEL spike=multiarch\n' > "$DOCKER_CONFIG/Dockerfile"
  # Without the containerd image store only a separate builder can build for several platforms.
  case $(docker info --format '{{.DriverStatus}}') in
    *containerd*) BUILDER=default ;;
    *) BUILDER=registry-spike
       docker buildx create --name $BUILDER --driver docker-container --driver-opt network=host >/dev/null ;;
  esac
  check ok "6 buildx multi-arch push, builder $BUILDER" docker buildx build --builder $BUILDER \
    --platform linux/amd64,linux/arm64 --push -t "$HOST/alice/app:multi" "$DOCKER_CONFIG"
  check ok "7 imagetools inspect" docker buildx imagetools inspect "$HOST/alice/app:multi"
  if [ $BUILDER != default ]; then docker buildx rm $BUILDER >/dev/null 2>&1; fi
else
  echo "SKIP | 6 buildx multi-arch push | buildx is not installed"
fi

docker image rm -f "$HOST/alice/app:v1" "$HOST/alice/app:v2" "$HOST/alice/app:forbidden" "$HOST/alice/app:multi" \
  "$HOST/alice/private:v1" "$HOST/alice/unknown:v1" "$HOST/official:v1" "$HOST/official:forbidden" >/dev/null 2>&1
exit $FAILED

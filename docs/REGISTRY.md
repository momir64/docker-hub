# Registry: spike results and decisions

Results of the registry spike (REG-01). The spike is a small stand-alone stack in `scripts/registry_spike/`: `registry:3.1.5` behind nginx, with a throw-away token endpoint and event listener. It is not part of the product stack, which has its own `registry/` folder and `registry` service.

```
docker compose -f scripts/registry_spike/docker-compose.yml up -d --wait
sh scripts/registry_spike/check_cli.sh
docker compose -f scripts/registry_spike/docker-compose.yml down -v
```

`check_cli.sh` drives the real Docker CLI (on Windows run it from Git Bash or WSL) and prints PASS or FAIL per check. It keeps its logins in a temporary folder. Port 8080 must be free. Received events are written to `scripts/registry_spike/captured/` (git-ignored).

## Decisions

| Point | Decision |
|---|---|
| Registry image | `registry:3.1.5`, pinned. Unlike 2.8.3 it deletes a single tag with one call. The `kid` of a token is the RFC 7638 thumbprint of the key, not the libtrust format of version 2 |
| Realm | `http://localhost:8080/registry/token/`. It works on every engine tested below, the `host.docker.internal` fallback was not needed |
| Config values | `registry/config.yml` is a template with `${NAME}` placeholders, `registry/entrypoint.sh` fills it from the environment with `sed`, writes it to `/etc/distribution/config.yml` in the container and starts the registry. Values must not contain `\|`, `&`, `\` or quotes. Only `REGISTRY_HTTP_SECRET` is read by the registry itself |
| Keys | The app entrypoint runs `generate_registry_keys`, which writes `auth.key` and `auth.crt` to the `registry_keys` volume when one of them is missing. The registry gets only the certificate from the volume, read-only as `/keys/auth.crt` |
| Healthcheck | `wget -q -O /dev/null http://127.0.0.1:5001/debug/health`, with `http.debug.addr: :5001`. The port is not published. `/v2/` is not usable, it answers 401 |
| Start order | The registry waits for `app: service_healthy`, because it reads the certificate only at start |
| Events | `ignore.actions: [pull]` and `ignore.mediatypes: [application/octet-stream]`. Checked: a pull then sends nothing, a delete still arrives |
| Event timeout | `timeout: 30s`. The registry sends events one by one and repeats an event until it gets a success in time. A sync reads every tag, 300 tags take about 1.4 s, so 2 s was too close. Waiting events are kept in memory only and are lost when the registry stops, `sync_registry` repairs that |

## Nginx settings

Each row was checked by pushing an image with a 5 MB layer without that setting.

| Setting | Needed | Without it |
|---|---|---|
| `client_max_body_size 0` | yes | `413 Request Entity Too Large` |
| `proxy_set_header Host $http_host` | yes | The upload URL points to `http://registry:5000`, the push fails with `lookup registry: no such host` |
| `resolver 127.0.0.11` and a variable in `proxy_pass` | yes | Nginx does not start while an upstream is missing (spec 6.4, not repeated here) |
| `proxy_request_buffering off`, `proxy_buffering off`, `proxy_http_version 1.1`, long timeouts, `X-Forwarded-*` | no, kept | The 5 MB push works without them. Kept so that large layers are streamed and not cut off by a timeout |

## Docker CLI compatibility

Row numbers are those of spec 6.5. Checked on 2026-12-26 and 2026-12-27 with `registry:2.8.3`. Repeated with `registry:3.1.5` on 2026-12-28, on Docker Desktop on macOS (29.10.2, containerd store on), on a Linux engine with the store off (29.10.2), on Docker Desktop on Windows (29.10.2, containerd store on) and on native Linux (29.10.2, store off): every row passes.

| Row | Docker Desktop on macOS, containerd store on (29.6.2, arm64) | Linux engine, containerd store on (29.10.2, arm64) | Linux engine, containerd store off (29.10.2, arm64) | Docker Desktop on Windows, containerd store on and off (29.10.2) |
|---|---|---|---|---|
| 1 login, right and wrong password | pass | pass | pass | pass |
| 2 logout | pass | pass | pass | pass |
| 3 push: own, same tag twice, second tag, unknown repository, without WRITE, without login | pass | pass | pass | pass |
| 4 pull: anonymous, private, by digest, without READ | pass | pass | pass | pass |
| 5 official repository `<name>` | pass | pass | pass | pass |
| 6 `buildx` multi-arch push | pass | pass | pass, with a `docker-container` builder | pass, with a `docker-container` builder when the store is off |
| 7 `buildx imagetools inspect` | pass | pass | pass | pass |

The Linux engines are real `dockerd` processes in `docker:29-dind` containers that share the network of nginx. A native installation (Linux Mint 22.3, amd64, containerd store on and off) passes the same checks.

What the CLI prints:

| Case | Output |
|---|---|
| Wrong password, token endpoint answers `401 {"details": "..."}` | `Error response from daemon: Get "http://localhost:8080/v2/": unauthorized: <text of details>` |
| Denied push, containerd store on | `push access denied, repository does not exist or may require authorization: server message: insufficient_scope: authorization failed` |
| Denied push, containerd store off | `denied: requested access to the resource is denied` |
| Denied pull | `pull access denied for <image>, repository does not exist or may require 'docker login'` |

## What the token endpoint receives

Recorded in the spike, `TokenView` handles all of it.

- `docker login` is always `GET` with Basic credentials and no `scope`, on every engine.
- With the containerd store on, a push or pull of a logged-in user is a `POST` with `grant_type=password` and `username`, `password`, `service`, `scope` in the form body. Several scopes are separated by spaces in one field.
- With the store off everything is `GET`, with repeated `scope` parameters.
- Anonymous requests are `GET` without credentials in both modes.
- One request may name the same repository twice (`pull` and `pull,push`), and other repositories for blob mounts. The order of the actions varies (`push,pull`).
- The answer carries the token as both `token` and `access_token`.

## What the events look like

Real events are in `app/apps/registry/tests/fixtures/`, for REG-04.

- One multi-arch push sends one event per platform manifest without `tag` (`event_push_index_child.json`) and one for the index with `tag` (`event_push_index.json`).
- `DELETE` of a tag sends one event with `tag` and an empty `digest` (`event_delete_tag.json`). `DELETE` by digest sends one event with `digest` and no `tag` (`event_delete_digest.json`), and one more for each tag it removed. `mediaType` is an empty string in all of them, so the handler must not rely on these fields.

## What the registry API answers

`HttpRegistryClient` was run against the spike registry as well, not only against mocked HTTP.

- `GET /v2/<name>/tags/list` sends pages of `n` tags. A `Link: rel="next"` header announces another page, the client follows it.
- `DELETE /v2/<name>/manifests/<tag>` removes only that tag and answers 202, or 404 when it does not exist. The manifest stays, also when it was the last tag. `DELETE` by digest removes the manifest and every tag that points to it.
- When every tag of a repository was deleted the answer is 200 with `"tags": null`. A repository that was never pushed answers `404 NAME_UNKNOWN`. Both mean an empty list.
- A token without the needed action answers 401, not 403.

## Pitfalls

| Symptom | Cause and fix |
|---|---|
| `token signed by untrusted key` in the registry log, every request answers 401 | The key changed while the registry was running. Restart the registry (`docker compose restart registry`). The keys are in a volume, so they survive a restart of `app` |
| A push without WRITE reports success | The tag already has the same digest and the user may pull. The CLI finds it and uploads nothing, so nothing was written. Test denied pushes with a tag that does not exist |
| `Multi-platform build is not supported for the docker driver` | The containerd store is off. `docker buildx create --name multi --driver docker-container --driver-opt network=host`, then build with `--builder multi` |
| Login still works after deleting `config.json` | With an empty config the CLI stores passwords in the macOS Keychain or another OS store. Use `docker logout localhost:8080` |
| The registry answers without authentication | Version 3 reads `/etc/distribution/config.yml`. A config at `/etc/docker/registry/config.yml`, the path of version 2, is ignored |
| `Ignoring unrecognized environment variable REGISTRY_...` at start | The registry reads every `REGISTRY_*` variable as configuration. Harmless |

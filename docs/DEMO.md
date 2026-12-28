# Demo

## Clean-clone check

Run it with Docker running and port 8080 free:

```
git clone https://github.com/momir64/docker-hub.git
cd docker-hub
cp .env.example .env
docker compose up --build --detach --wait
```

On Linux, if `id -u` is not 1000, run `sudo chown 1000 secrets` before the last command.

If the stack has run on this machine before, also run `docker compose down -v` before the last command. It deletes the old data, without it the super admin already exists and no password file is written.

| Check | Expected |
|---|---|
| `docker compose ps` | `app`, `db`, `cache` and `nginx` are healthy |
| http://localhost:8080 | a page opens, most pages are still placeholders |
| `curl -I http://localhost:8080/static/common/assets/css/base.css` | `200`, `Server: nginx` |
| `curl -i http://localhost:8080/health/` | `200`, `Server: nginx`, `ok` |
| `secrets/superadmin_password.txt` | the file exists |
| Sign in at http://localhost:8080/accounts/login/ as `superadmin` with the password from that file | a new password is required, after saving it you stay signed in |

In Windows PowerShell 5, type `curl.exe` instead of `curl`. `docker compose down` stops the stack, with `-v` it also deletes the data.

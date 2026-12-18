# Production Deployment

This guide covers a single Budgie instance on Debian 13, using the production
Compose configuration and `budgie.site`. Run the server setup commands from an
EC2 administrator account with `sudo`; run the application commands as `budgie`.

## 1. Prepare the server

Create a Debian 13 EC2 instance with a stable public IPv4 address. In its
security group, allow:

| Port | Source | Purpose |
| --- | --- | --- |
| 22/TCP | Your trusted IP addresses | SSH |
| 80/TCP | `0.0.0.0/0` | HTTP and Let's Encrypt validation |
| 443/TCP | `0.0.0.0/0` | HTTPS |

If you use IPv6, add matching IPv6 rules for ports 80 and 443. Point the
`budgie.site` DNS A record at the instance's public IPv4 address before
requesting a certificate.

If the `budgie` service account does not exist, create it. Then install the
host tools:

```bash
getent passwd budgie >/dev/null || sudo adduser --disabled-password --gecos "" budgie
sudo apt update
sudo apt install -y git python3 cron logrotate nano ca-certificates curl
```

Install Docker Engine from its official Debian repository, following the
[Docker instructions](https://docs.docker.com/engine/install/debian/). Install
`docker-ce`, `docker-ce-cli`, `containerd.io`, `docker-buildx-plugin` and
`docker-compose-plugin`. Enable Docker and cron, and allow `budgie` to access
the Docker daemon:

```bash
sudo systemctl enable --now docker
sudo systemctl enable --now cron
sudo usermod -aG docker budgie
```

Log out and back in after changing group membership. The Docker group grants
root-equivalent access to the server.

## 2. Configure Budgie

Clone the repository as `budgie`:

```bash
git clone https://github.com/rheinitz/budgie.git /home/budgie/budgie
cd /home/budgie/budgie
cp .env.local.example .env.local
```

Edit `.env.local` and set `APP_ENV='prod'`. Replace both example secrets with
separate random values. Generate a value with:

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(50))'
```

Run it once for `DJANGO_SECRET_KEY` and again for `POSTGRES_PASSWORD`. Keep the
values quoted as in the example file. Do not commit or share `.env.local`.
`.env.local.example` is only a template; editing it does not change the
existing `.env.local` used by the scripts.

Add `RESEND_API_KEY` to `.env.local` for production email. Verify the
`budgie.site` domain in Resend before sending from `noreply@budgie.site`.
Keep the API key private. After changing it on an existing deployment,
recreate the web container with `./forge.sh up -d --wait web` to apply it.

The production domain, allowed host, HTTPS settings and certificate volume
names are in `env/prod/.env`. They are set for `budgie.site`; update `DOMAIN`
there if deploying another domain. `CERTBOT_EMAIL` is optional and can be set
in `.env.local`; it is used as the Let's Encrypt account contact, not for
certificate expiry reminders.

Check that the production Compose configuration is valid without printing its
resolved values:

```bash
./forge.sh config --quiet
```

## 3. Start HTTPS

Confirm that the DNS record is active and that port 80 is reachable from the
internet. By default, bootstrap requests a production certificate:

```bash
./scripts/certs.sh bootstrap
```

For a first-boot test against Let's Encrypt staging, set the override on the
command:

```bash
CERTBOT_STAGING=true ./scripts/certs.sh bootstrap
```

Only use staging with a fresh or disposable certificate volume. Staging
certificates are not trusted by browsers, and bootstrap will report an existing
managed certificate instead of replacing it.

Bootstrap creates the external certificate volumes if they are missing,
starts the stack with a temporary self-signed certificate, and requests the
Let's Encrypt certificate. The temporary certificate lets nginx start before
the public certificate is issued. A browser warning while that certificate is
being used is expected; after successful issuance, nginx is reloaded with the
Let's Encrypt certificate.

Check service health and open <https://budgie.site/>:

```bash
./forge.sh ps
```

HTTP should redirect to HTTPS. Create the first administrator:

```bash
./forge.sh manage createsuperuser
```

## 4. Renew certificates

`certs.sh renew` asks Certbot to renew the certificate when it is due, checks
the nginx configuration, then reloads nginx. The script logs output to
`logs/certs.log` and prevents overlapping certificate operations.

Add a daily cron job for the `budgie` user:

```bash
crontab -e
```

Add these lines, adjusting the repository path if needed:

```cron
# Daily at 03:17: renew the certificate if it is due, then reload nginx.
17 3 * * * /home/budgie/budgie/scripts/certs.sh renew
# Daily at 03:47: log an error if the certificate expires within 14 days.
47 3 * * * /home/budgie/budgie/scripts/certs.sh check
```

Certbot renews a certificate about 30 days before it expires, so `check` only fails
when renewal has been failing for about two weeks. Search `logs/certs.log` for
`[ERROR]` to find it.

The schedule uses the server's local timezone. Verify the entry:

```bash
crontab -l
```

Cron is currently configured manually; Ansible will manage it in a later
infrastructure phase.

## Logs and troubleshooting

Rotate the script logs with the host's logrotate, adjusting the path in the
file if the repository is not at `/home/budgie/budgie`:

```bash
sudo cp infra/logrotate/budgie /etc/logrotate.d/budgie
sudo logrotate --debug /etc/logrotate.d/budgie
```

It rotates `logs/*.log` weekly and keeps eight compressed weeks.

- Certificate commands: `logs/certs.log`.
- Container logs: `./forge.sh logs nginx`, `./forge.sh logs web`, or another
  service name. Compose keeps three 10 MB files per container.
- nginx access lines end with `request_time`, `upstream_status` and
  `upstream_time`, which show slow or failing Django responses.
- Django log lines use Gunicorn's `[time] [process] [LEVEL]` prefix and add the
  logger name, for example `[...] [ERROR] django.request: ...`.
- **HTTP 400 / Bad Request:** verify `APP_ENV='prod'` and that the request uses
  the domain configured in `env/prod/.env`.
- **Certificate challenge fails:** verify the DNS A record points to this
  server and inbound port 80 is open. Certbot's challenge must be reachable
  over HTTP.
- **Let's Encrypt rate limit:** avoid repeated production issuance attempts.
  `CERTBOT_STAGING=true` uses the staging service for testing, but its
  certificates are not trusted by browsers. Do not switch an existing live
  certificate volume to staging as a troubleshooting shortcut.
- **nginx does not start:** inspect `./forge.sh logs nginx` and
  `logs/certs.log`. Bootstrap restores a temporary certificate if issuance
  fails before Certbot creates a managed certificate.
- **Reset email missing:** check the Resend Emails dashboard and the recipient's
  spam folder. Confirm the domain is verified and the web container was
  recreated after setting `RESEND_API_KEY`; check `./forge.sh logs web` for
  SMTP errors. Reset requests for unknown or inactive accounts show the same
  confirmation page but do not send email.
- **HTTP 429 on an authentication page:** nginx limits requests to login,
  registration and password-reset routes by client IP. Wait before retrying;
  limited requests are recorded in nginx logs.

Do not run `./forge.sh down --volumes` or remove the production volumes during
routine operations. That can delete the database, media, or certificates.

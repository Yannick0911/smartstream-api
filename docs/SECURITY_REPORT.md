# Security Report

Last full audit: 2026-12-15. Every control below is covered by a test in `smartstream_core/tests/`.

## Threat model

Untrusted inputs: API callers (video, previous-episode and webhook URLs), the media and playlists served by those URLs, and dashboard visitors. Assets: tenant data and results, API keys, the worker host and its network (cloud metadata, Redis, Postgres).

## Controls

| Area | Control |
|---|---|
| SSRF | Every outbound request (playlists, variants, segments, webhooks) goes through `safe_stream`: one DNS resolution, **all** resolved IPs must be `is_global` and non-multicast (blocks RFC1918, loopback, link-local/IMDS, CGNAT `100.64/10`, IPv4-mapped IPv6, decimal/hex IP tricks), credentials in URLs refused, redirects never followed. |
| DNS rebinding | The connection is pinned to the vetted IP; `Host` and TLS SNI keep the original name, so certificates are still verified. |
| Resource exhaustion | Playlist ≤ 2 MiB, segment ≤ 32 MiB, window ≤ 600 segments and ≤ 1 GiB, HTTP timeouts, subprocess timeouts with forced kill, job timeout 15 min. |
| Local file read | `file://` sources only when `ENVIRONMENT=development`; the default is `production`. |
| Media parsing | FFmpeg runs on local temp files only, as an argv list without a shell, with timeouts and a forced kill; frame geometry is validated before decoding (no gigabyte frames from a hostile aspect ratio); the Docker image ships FFmpeg 7 (Debian trixie), which refuses HLS playlists disguised as media. |
| Queue | ARQ jobs are serialized as JSON, not pickle (no deserialization RCE via Redis). Redis requires a password; every port binds to `127.0.0.1`. |
| Authentication | API keys (`ss_live_…`, 256-bit) stored as SHA-256 only, shown once. |
| Authorization | Results, task status, markers and overrides are scoped to the owning client; foreign and unknown task ids both return 404. |
| Abuse | `POST /analyze` 30/min per key, `POST /clients/register` 3/h per IP (real client IP via `--proxy-headers`), quota checked per plan, billing on real media duration. |
| Webhooks | `X-SmartStream-Signature: t=<unix>,v1=<HMAC-SHA256(secret, "<t>.<body>")>`, per-client secret, 3 attempts with backoff. |
| Admin | Mounted only when `ADMIN_PASSWORD` (≥ 16 chars) is set; constant-time comparison; session secret separate from the password; cookie `HttpOnly`, `Secure` in production, `SameSite=Strict`, 8 h. |
| Errors | Validation errors return `loc/msg/type` only (no input echo); unhandled errors are logged server-side and answered with a generic 500. |
| HTTP headers | API: `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, HSTS. Frontend: strict CSP (`connect-src 'self'`, `frame-ancestors 'none'`), Permissions-Policy. |
| Dashboard | The API key never reaches browser JavaScript: it lives in an `HttpOnly; SameSite=Strict` cookie scoped to `/api`, attached server-side by an allow-listed proxy with an Origin check on mutations. |
| SDK | The player SDK takes markers, not keys: integrators fetch markers from their own backend. |
| Container | Non-root user, read-only root filesystem, all capabilities dropped, `no-new-privileges`, healthcheck. |
| Supply chain | CI runs `ruff` (incl. Bandit `S` rules), `pytest`, `pip-audit`, `npm audit`, gitleaks; Dependabot weekly. Pre-commit gitleaks hook. |

## 2026-12-15 audit: findings and status

| Severity | Finding | Status |
|---|---|---|
| Critical | Redis published on `0.0.0.0` without password + pickle job serialization (RCE) | Fixed |
| Critical | `file://` accepted by default (`environment` defaulted to `development`) | Fixed |
| High | SSRF via HLS master playlist variant (fetched without validation) | Fixed |
| High | SSRF filter missed CGNAT, multicast; vulnerable to DNS rebinding | Fixed |
| High | Secret API key exposed to browsers (SDK, JS-readable cookie) | Fixed |
| High | Admin password = session key, hard-coded default, non-constant-time | Fixed |
| Medium | IDOR on `GET /analyze/{task_id}` | Fixed |
| Medium | Quota bypass (no `/analyze` rate limit, flat 0.4 h billing) | Fixed |
| Medium | Unbounded playlist / segment count (disk and RAM DoS) | Fixed |
| Medium | Overrides and cache shared across tenants | Fixed (cache removed) |
| Medium | Unsigned webhooks | Fixed |
| Low | Plaintext API keys in DB, root container, no CSP, input echo in 422 | Fixed |

Residual risks: free accounts can be farmed by rotating IPs (3/h/IP); add e-mail verification or a captcha before a public launch. Online payment is not implemented.

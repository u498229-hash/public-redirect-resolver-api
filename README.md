# Earnlinks Resolver API (prototype)

# Public Redirect Resolver API (prototype)
Standalone HTTP API for resolving ordinary public redirects from HTTP/HTTPS URLs. This prototype accepts different domains but is not a hosted service and does not bypass site-specific gates.

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --host 127.0.0.1 --port 8000
```

OpenAPI docs: `http://127.0.0.1:8000/docs`

## Call it

```bash
curl -X POST http://127.0.0.1:8000/bypass \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://earnlinks.in/G2ts"}'
```

A GET form is also available:

```bash
curl --get http://127.0.0.1:8000/bypass \
  --data-urlencode 'url=https://earnlinks.in/G2ts'
```

The JSON response includes `status`, `input_url`, `final_url`, and the redirect `chain`.

## Protect before hosting

The server binds to localhost by default. If you expose it on a network, set a long random bearer token and use HTTPS at the reverse proxy:

```bash
export API_TOKEN='replace-with-a-long-random-secret'
uvicorn app:app --host 0.0.0.0 --port 8000
```

Send `Authorization: Bearer <token>` with requests. Keep the token private.

## Limits

- Accepts any HTTP/HTTPS input domain that resolves to public IP addresses; local, private, and reserved network destinations are blocked.
- It follows regular HTTP redirects, HTML meta refresh, and simple literal JavaScript location redirects without executing JavaScript.
- It does not defeat CAPTCHA, timers, login/task gates, or other access controls, and does not run the bookmarklet or its obfuscated third-party scripts.
- A URL that needs site-specific interaction may return the interstitial page instead of its final destination.

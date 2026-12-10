# Deploying on Render

This deploys the generic public redirect resolver. It does not reproduce the bookmarklet or bypass CAPTCHA, timers, login/task gates, or ad-view requirements.

## Deploy

1. Upload `app.py`, `requirements.txt`, and `render.yaml` to a GitHub repository you control.
2. In Render, create a new **Blueprint** and connect that repository. Render reads `render.yaml` and creates the web service.
3. Wait for the deploy to finish. Copy the service URL from Render, then find the generated `API_TOKEN` in the service's environment settings. Keep the token private.

## Test in Chrome

1. Open `https://YOUR-SERVICE.onrender.com/docs`.
2. Click **Authorize** and enter the generated token only (do not type the word `Bearer`).
3. Open `GET /bypass`, click **Try it out**, and set `url` to a shortlink you want to test.
4. Click **Execute**. For ordinary HTTP redirects, meta refreshes, or simple literal JavaScript redirects, the JSON response's `final_url` contains the destination.

Use `/docs` for the browser test because the browser address bar cannot add the bearer-token header. If a shortlink needs the bookmarklet's page session or a site-specific task/captcha flow, this resolver will not return the bookmarklet's bypass result.

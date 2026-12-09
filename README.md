# Biashara Manager

Track your small business's products, sales, stock, and expenses in one place.

## Deployment configuration

1. Create a Supabase project. In **Connect**, copy the **Session pooler**
   connection URI; keep it private.
2. In Google Cloud, create an OAuth client with application type **Web
   application**. Add your deployed Streamlit app's callback URL to its
   authorized redirect URIs:
   `https://YOUR_APP_URL/oauth2callback`
3. In Streamlit Community Cloud, open the app's **Settings → Secrets** and
   copy the structure from `.streamlit/secrets.toml.example`. Replace the
   placeholders with the full Supabase URI, the Google client ID and secret,
   your deployed callback URL, and a long random `cookie_secret`.
4. Save the secrets and redeploy. Database tables are created by the app on
   startup. Every signed-in user's businesses and records are scoped to their
   verified Google email.

Never put the real connection URI, OAuth client secret, or cookie secret in
GitHub, source files, screenshots, or chat. Do not share the Supabase database
password.

The current SQLite database is test data and is not imported into Supabase.
The app's backup download is scoped to the signed-in owner's businesses.

## Staged PWA preview

The new Biashara PWA is a separate preview and does not replace the live
Streamlit app. It uses the same Supabase database and the existing owner-email
checks; the database URI and Google client secret are only used by the server.
The first stage covers Google sign-in, businesses, products, overview, and
online/offline sales. Expenses, restocks, daily records, and reports are not
part of this preview yet.

To run it locally, install `requirements-pwa.txt`, copy `.env.example` to
`.env` in the repository root, and fill in the values there. `.env` is ignored
by Git and must never be committed:

- `APP_ENV=development`
- `DATABASE_URL` with the same private Supabase connection URI used by the
  current app
- `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`
- `GOOGLE_REDIRECT_URI=http://localhost:8000/auth/callback`
- `SESSION_SECRET` (optional for local development; production must use a long
  random secret)

Keep the `.env` file on this computer and do not paste its contents into chat.
Add `http://localhost:8000/auth/callback` as an additional authorized redirect
URI on the existing Google OAuth client; keep the deployed Streamlit callback
in place. Start the preview with
`py -3 -m uvicorn pwa_api:app --host 127.0.0.1 --port 8000`, then open
`http://localhost:8000`. Do not deploy or switch users to the preview until
authentication, data access, and offline-sale syncing have been verified.

The PWA uses the existing checkout's `biashara-offline` IndexedDB name and
schema and does not clear its offline queue. Browser storage is isolated by
origin, so this localhost preview cannot read the live app's queue. Before
moving users to a different production domain, open the existing app online
and sync pending offline sales on each device.

## Offline checkout

To install Biashara Manager on iPhone with the Biashara icon, open the install
page from the Manager sidebar in Safari and choose **Share → Add to Home
Screen**. The Home Screen app launches the Manager through the branded install
page. Sync any pending offline sales before removing an older Home Screen app.

The offline sales page is a separate, installable page at
`/app/static/offline/index.html`. Each device must sign in and open the online
Sales page first so its business and full product list are saved locally. While
offline, search for an existing product, add each item to the sale, and save the
complete sale on the device. New products must be added in Biashara Manager
while online; open the online Sales page again to refresh the offline catalog.
This catalog setup is needed once per browser/device, not before each sale.
Open the offline page once while online so its files are cached; then it can
record sales without a connection.

Offline sales stay in that device's browser until the user signs in again and
opens the online Sales page. Do not clear the browser's site data or uninstall
the offline page until pending sales have synced. If several devices record sales
while disconnected, synced sales are kept and stock that falls below zero must
be checked by the business owner. Use a device protected with a screen lock;
pending sales are stored locally in that browser.


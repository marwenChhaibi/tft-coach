# Public link through a Cloudflare Quick Tunnel

**What:** `docker-compose.yml` has a new optional `tunnel` service, under the `share` profile. It runs
`cloudflare/cloudflared` (pinned to 2026.12.0) and gives the web app a free `https://<random>.trycloudflare.com` address.
It needs no account and no open port on the router.

- Start: `docker compose --profile share up -d tunnel`, then read the address with `docker compose logs tunnel`.
- Stop: `docker compose stop tunnel`. A plain `docker compose up` doesn't start it.

**Why:** Marwen asked for a link to open the app away from the PC. The Tokyo server is stopped to save money,
and the app reads MetaTFT recordings that live on this PC. So the link is served from here: it's free and
always shows live data.

**Limits:**
- The link works only while the PC and the containers run, and it changes on every start.
- There's no login: anyone with the address can see the games, rank and Riot ID.
- No key is reachable through it. The API only reads `data/`, which holds no keys, and `.env` is never mounted.

**Checked 21 Dec:** `/`, `/meta` and `/lobby` gave 200 through the tunnel, as did `/api/profile` and an icon.
The first request gave a 530 for a few seconds while the tunnel connected.

# TFT coach: getting started

TFT coach reviews your Teamfight Tactics games **after** they end. For each game it shows:

- your round-by-round level, gold, rolls, 2-star units and HP;
- the same numbers for challenger players and for the lobby's top 4;
- your costliest mistakes and habits;
- the best comps, openers and items for the current patch.

It never runs or advises during a game, which keeps it within Riot's rules for third-party tools.
Everything runs on your PC. Your games aren't sent anywhere.

## What you need

| What | Why | Cost |
|---|---|---|
| Windows 10 or 11, 8 GB RAM or more | Docker needs it | – |
| [Docker Desktop](https://www.docker.com/products/docker-desktop/) | it runs the app; nothing else gets installed | free for personal use |
| [MetaTFT app](https://www.metatft.com/app), which runs inside Overwolf | it records every round of your games on your PC; the coach reads those recordings | free |
| *(optional)* a Riot developer key | shows your rank on the Profile page | free |

The coach can only see games played **while the MetaTFT app was open**. Games played before you installed it
won't show up.

## Setup (about 10 minutes)

1. **Install Docker Desktop**, start it, and wait until it says *Engine running*.
   If it asks to install or update WSL, say yes and restart the PC.
2. **Install the MetaTFT app** and sign in. Play **one ranked TFT game** with it open.
3. **Get the code** into a folder you'll keep, for example `Documents`. Either:
   - with Git, run this in a terminal in that folder:

     ```powershell
     git clone https://github.com/marwenChhaibi/tft-coach.git
     ```

   - or without Git: on <https://github.com/marwenChhaibi/tft-coach> click **Code → Download ZIP**, then unzip it.
     The folder will be called `tft-coach-main`.

   The refresh task points at this folder, so don't move it later. If you do, run step 4 again.
4. In that folder, **right-click on an empty spot, choose *Open in Terminal***, and run:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
   ```

   It checks Docker and MetaTFT, builds the app (3–5 minutes the first time), starts it,
   and adds a hidden task that refreshes your reports every 5 minutes. It ends with **DONE**.
5. *(optional, for your rank)* Get a key and create a file named `.env` in the folder:
   1. Sign in at <https://developer.riotgames.com> with your Riot account and copy the
      *Development API Key*.
   2. Copy `.env.example` to `.env` and fill in the three lines. `TFT_PLATFORM` is your server:
      `euw1`, `eun1`, `na1`, `kr`, `br1` and so on.

      ```
      RIOT_API_KEY=RGAPI-...
      TFT_PLATFORM=euw1
      TFT_RIOT_ID=YourName#TAG
      ```

   3. A development key **expires every 24 hours**. When it does, only the rank stops updating;
      paste a new key whenever you like. Never share this file.

Then open **<http://127.0.0.1:8780>**.

## What you see, and when

| Page | Shows | Ready |
|---|---|---|
| Games | every game MetaTFT recorded, with its rounds and mistakes | a few minutes after setup |
| Profile | averages, top-4 rate, costliest habits, advice | after your first games load |
| Meta | best comps, openers, starters and items | after the first download of top players' games, which runs in the background for the first hours |
| Challengers | you vs challengers, round by round | same as Meta |
| Lobby | what the players in your games played and what beat you | after your first games load |

After each game, a new report appears within about 5 minutes. The refresh task runs
hidden: no window opens, and it does nothing while a game is running.

## Everyday use

- **The app stops when Docker Desktop is closed.** After a restart, open Docker Desktop and the app,
  then run `docker compose up -d api web` from the folder.
- **Update to a new version:** run `git pull` in the folder (or download the ZIP again and copy it over, keeping your `data` folder
  and `.env`), then run step 4 again.
- **Share your app with a friend:** run the command below, then send the friend the
  `https://….trycloudflare.com` link printed in the logs. It works only while your PC is on, it has no login,
  and it changes each time you start it.

  ```powershell
  docker compose --profile share up -d tunnel; Start-Sleep 15; docker compose logs tunnel | Select-String trycloudflare
  ```

  To stop sharing:

  ```powershell
  docker compose stop tunnel
  ```

- **Remove everything:**

  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts\uninstall.ps1
  ```

  This leaves your `data` folder and the MetaTFT app as they are.

## If something is wrong

| Problem | Fix |
|---|---|
| Setup says *Docker is not running* | Start Docker Desktop, wait for *Engine running*, then run the setup again |
| Setup says *No MetaTFT recordings found* | Play one game with the MetaTFT app open, then run the setup again |
| The page doesn't open | Docker Desktop is closed or the app stopped: start Docker Desktop, then run `docker compose up -d api web` from the folder |
| No games in the app | Wait 5 minutes after a game. Check that MetaTFT was open during the game. Last run's log: `data\refresh-last.log` |
| Meta or Challengers pages are empty | The first download can take a few hours; progress is in `data\challengers-last.log` |
| No rank on the Profile page | No `.env`, or the key expired: paste a new key from developer.riotgames.com |

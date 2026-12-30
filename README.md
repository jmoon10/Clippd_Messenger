# ⛳ Clippd Messenger

A Telegram bot for following college golf teams across divisions. I built it to check a shortlist of schools in one chat instead of searching [Clippd’s leaderboard](https://scoreboard.clippd.com/rankings) for each team.

**Python · Scrapy · MongoDB Atlas · python-telegram-bot**

## What it looks like

Send `/rankings` to refresh the teams you follow. Each number belongs to that team’s division and gender. The example below uses sample ranks.

> **⛳ Rankings · 2**
>
> **Men’s · NCAA Division I**<br>
> **#1** Oklahoma State University
>
> **Women’s · NCAA Division III**<br>
> **#7** Trinity University (Texas)

## Commands

| Send in Telegram | What happens |
| --- | --- |
| `/rankings` | Refreshes Clippd rankings and groups them by division, men’s teams first. Each group is sorted by rank. |
| `/teams` | Uses the same groups as `/rankings`, with schools listed A–Z within each division. |
| `/add Oklahoma State 1` | Looks up the team on Clippd and saves its rank. |
| `/remove Trinity` | Removes one matching team. If several match, the list stays unchanged. |
| `/help` | Shows command examples and accepted divisions. |

**Adding teams.** Enter the full or short school name and division. **Men’s teams are the default.** Both `/add Oklahoma State 1` and `/add Oklahoma State 1 men` select the men’s team. Use `/add Oklahoma State 1 women` for the women’s team. Use `1`, `2`, `3`, `NAIA`, `NJCAA I`, `NJCAA II`, or `NJCAA III`.

**Narrowing a removal.** An exact school name takes priority over a partial match. If you follow both programs at one school, try `/remove Trinity women` or `/remove Trinity 3 women`.

## How it works

[The bot](clippd_messenger/bot.py) listens for commands in one configured Telegram chat. [Team management](clippd_messenger/my_teams.py) uses the [Scrapy spider’s matching rules](clippd_messenger/clippd_messenger/spiders/rankings.py) to check the school, division and gender before saving a team in MongoDB.

`/teams` reads the saved list directly. `/rankings` checks up to four schools at a time in worker threads. If Clippd can’t confirm a new rank, the bot labels the previous rank as saved data and continues with the other schools.

## Engineering challenges

### Matching the right school

Clippd’s search can return several schools for a partial name. I matched results against both the official school name and the short leaderboard name, then checked division and gender. An add succeeds only when one ranked result matches.

The reverse problem showed up when I tried to remove `Trinity University (Texas)`. MongoDB interpreted the parentheses as a regex group and missed the saved name. Escaping the input fixed the lookup. The removal code now checks for ambiguity and deletes by document ID.

### Moving from scheduled delivery to on-demand updates

I initially tested scheduled Telegram updates with GitHub Actions. My laptop could reach MongoDB Atlas, but the hosted runner timed out because its IP address differed from mine. I used the Atlas API to grant temporary access for each run and revoke it afterward.

Manual runs succeeded, but the scheduled trigger produced no recorded runs during testing. I moved the refresh into `/rankings` so users can request current standings directly. This removed the need for a hosted scheduler and temporary network access.

## Run locally

Use Python 3.15, a Telegram bot token, a numeric chat ID and a MongoDB database accessible from the host. From the repository root on Linux or macOS, set up the environment.

```bash
python3.15 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Create a local `.env` in the repository root. Replace the placeholders and keep credentials out of Git.

```dotenv
TELEGRAM_BOT_TOKEN=<bot-token>
TELEGRAM_CHAT_ID=<numeric-chat-id>
MONGO_URI=<mongodb-connection-string>
MONGO_DB=clippd_rankings
```

### Listen for commands

```bash
python clippd_messenger/bot.py
```

The bot sends the command guide to the configured chat each time it starts. Send `/help` to see it again. Run one polling process per token. Everyone in a configured group chat shares the same followed teams.

### Optional manual Telegram delivery test

I used [main.py](clippd_messenger/main.py) and [messenger.py](clippd_messenger/messenger.py) to test sending a Telegram summary without starting the interactive bot. `main.py` refreshes the followed teams with Scrapy, then calls `messenger.py` to format and send one message. Check the configured chat to confirm delivery.

From the repository root, run the following in a separate terminal with the virtual environment active. The working directory lets Scrapy find `scrapy.cfg`.

```bash
cd clippd_messenger
python main.py
```

This writes to MongoDB and sends a real Telegram message. To preview a single lookup without saving it or sending a message, run this from the same directory.

```bash
scrapy crawl rankings -a team="Oklahoma State" -a division=1 -a gender=men -s ITEM_PIPELINES='{}' -O -:json
```

## Tests

From the repository root with the virtual environment active, run the [offline tests](clippd_messenger/tests).

```bash
cd clippd_messenger
python -m unittest discover -s tests -v
```

The tests cover search filters, short-name matching, duplicate adds, ambiguous removals, MongoDB updates, menu registration, ranking order and long Telegram replies. They use simulated responses and leave live teams and chats untouched.

import asyncio
import logging
import os
from html import escape

from dotenv import load_dotenv
from telegram import BotCommand
from telegram.error import TelegramError
from telegram.ext import Application, CommandHandler, filters

import my_teams
from clippd_messenger.items import normalize_division

load_dotenv()
logger = logging.getLogger(__name__)

ADD_USAGE = """<b>Follow a team</b>
/add · school, division, optional gender
Men’s teams are the default. You can also specify men or women.
<code>/add Oklahoma State 1</code>
<code>/add Oklahoma State 1 men</code>
<code>/add Oklahoma State 1 women</code>"""

REMOVE_USAGE = """<b>Unfollow a team</b>
/remove · school name
<code>/remove Oklahoma State</code>
Add division or gender to narrow it down.
<code>/remove Trinity 3 women</code>"""

HELP = f"""⛳ <b>College golf tracker</b>

/rankings   Refresh rankings by division
/teams   Browse schools A–Z within each division

{ADD_USAGE}

{REMOVE_USAGE}

<b>Divisions</b>   1, 2, 3, NAIA, NJCAA I–III"""


def team_args(args):
    """Read optional filters from the right so school names can contain spaces."""
    words = list(args)
    gender = division = None
    if words:
        last = words[-1].casefold().replace("’", "'").removesuffix("'s")
        if last in ("men", "women"):
            gender = last
            words.pop()

    # Longest first: "NCAA Division I", "NJCAA I", "D1", "3", etc.
    for size in range(min(3, len(words)), 0, -1):
        try:
            division = normalize_division(" ".join(words[-size:]))
        except ValueError:
            continue
        del words[-size:]
        break
    return " ".join(words), division, gender


async def help_command(update, context):
    await update.message.reply_html(HELP)


async def add_command(update, context):
    name, division, gender = team_args(context.args)
    if not (name and division):
        await update.message.reply_html(ADD_USAGE)
        return
    team = {"name": name, "division": division, "gender": gender or "men"}
    result = await asyncio.to_thread(my_teams.add_team, team)
    if gender is None:
        result += "\n\nMen’s team selected by default. Add “women” for a women’s team."
    await update.message.reply_text(result)


async def remove_command(update, context):
    name, division, gender = team_args(context.args)
    if not name:
        await update.message.reply_html(REMOVE_USAGE)
        return
    result = await asyncio.to_thread(my_teams.remove_team, name, division, gender)
    await update.message.reply_text(result)


DIVISIONS = [
    "NCAA Division I", "NCAA Division II", "NCAA Division III",
    "NAIA", "NJCAA I", "NJCAA II", "NJCAA III",
]


def team_order(team, rankings):
    division = team["division"]
    position = DIVISIONS.index(division) if division in DIVISIONS else len(DIVISIONS)
    return (
        team["gender"] != "men", position, division,
        (team.get("ranking") or float("inf")) if rankings else 0,
        team["name"].casefold(),
    )


async def list_teams(update, *, rankings):
    load = my_teams.refresh_followed_teams if rankings else my_teams.get_teams
    teams = await asyncio.to_thread(load)
    if not teams:
        await update.message.reply_html("⛳ No teams followed yet.\n\n" + ADD_USAGE)
        return

    teams.sort(key=lambda team: team_order(team, rankings))

    heading = "⛳ Rankings" if rankings else "🏌️ Following"
    header = f"<b>{heading} · {len(teams)}</b>"
    text = header
    previous = None
    for team in teams:
        name = escape(team["name"])
        group = (team["gender"], team["division"])
        title = f"\n\n<b>{escape(team['gender'].title())}’s · {escape(team['division'])}</b>"
        if rankings:
            rank = team.get("ranking")
            prefix = f"#{rank}" if rank else "Unranked"
            line = f"\n<b>{prefix}</b>  {name}"
            if team.get("stale"):
                line += " <i>· Refresh failed, showing saved data</i>"
        else:
            line = f"\n• {name}"

        # Repeat the division on each page so ranks always have context.
        block = (title if previous != group else "") + line
        if len(text) + len(block) > 4000:
            await update.message.reply_html(text)
            text = header
            block = title + line
        text += block
        previous = group
    await update.message.reply_html(text)


async def teams_command(update, context):
    await list_teams(update, rankings=False)


async def rankings_command(update, context):
    await list_teams(update, rankings=True)


async def command_error(update, context):
    # Avoid logging exception text containing database credentials or bot URLs.
    logger.error("Command failed (%s)", type(context.error).__name__)
    if update and update.effective_message:
        await update.effective_message.reply_text(
            "I couldn't complete that command. Check /teams and try again."
        )


COMMANDS = [
    ("rankings", "⛳ Refresh rankings by division", rankings_command),
    ("teams", "🏌️ Followed teams by division", teams_command),
    ("add", "Follow a team · defaults to men", add_command),
    ("remove", "Unfollow a team by name", remove_command),
    ("help", "See examples and division options", help_command),
]


async def post_init(application: Application):
    await application.bot.set_my_commands(
        [BotCommand(name, description) for name, description, _ in COMMANDS]
    )

    try:
        await application.bot.send_message(
            chat_id=int(os.environ["TELEGRAM_CHAT_ID"]), text=HELP, parse_mode="HTML"
        )
    except TelegramError as error:
        logger.warning("Could not send startup help (%s)", type(error).__name__)


def main():
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        raise ValueError("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env.")
    app = Application.builder().token(token).post_init(post_init).build()

    # Only the configured chat can manage the shared list of teams.
    allowed_chat = filters.Chat(chat_id=int(chat_id)) & filters.UpdateType.MESSAGE
    for name, _, handler in COMMANDS:
        app.add_handler(CommandHandler(name, handler, filters=allowed_chat))
    app.add_error_handler(command_error)
    app.run_polling(allowed_updates=["message"])


if __name__ == "__main__":
    main()

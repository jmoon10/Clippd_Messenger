import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from urllib.parse import parse_qs, urlsplit

import bot
import my_teams


TRINITY = {
    "_id": 1,
    "name": "Trinity University (Texas)",
    "division": "NCAA Division III",
    "gender": "women",
    "ranking": 7,
}


class BotTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.reply = AsyncMock()
        self.update = SimpleNamespace(
            message=SimpleNamespace(reply_text=self.reply, reply_html=self.reply)
        )
        self.collection = Mock()
        collection = patch.object(my_teams, "get_collection", return_value=self.collection)
        collection.start()
        self.addCleanup(collection.stop)

    async def command(self, handler, args=""):
        self.reply.reset_mock()
        await handler(self.update, SimpleNamespace(args=args.split()))
        return self.reply.await_args.args[0]

    @patch.dict("os.environ", TELEGRAM_CHAT_ID="-123")
    async def test_menu_and_help(self):
        app = SimpleNamespace(bot=AsyncMock())
        await bot.post_init(app)
        commands = app.bot.set_my_commands.await_args.args[0]
        self.assertEqual([c.command for c in commands], ["rankings", "teams", "add", "remove", "help"])
        help_text = await self.command(bot.help_command)
        app.bot.send_message.assert_awaited_once_with(chat_id=-123, text=help_text, parse_mode="HTML")
        self.assertIn("/add Oklahoma State 1", help_text)
        self.assertIn("\n/add ", help_text)
        self.assertIn("Men’s teams are the default", help_text)
        self.assertIn("/rankings", help_text)
        self.assertIn("/remove Trinity 3 women", help_text)
        self.assertNotIn("/start", help_text)
        self.assertNotIn("/echo", help_text)

    @patch("my_teams.refresh_team", side_effect=lambda team: team)
    async def test_telegram_html_and_long_lists(self, refresh):
        self.collection.find.return_value = [
            dict(TRINITY, name=f"Texas A&M {n:03}") for n in range(200)
        ]
        await self.command(bot.rankings_command)
        messages = [call.args[0] for call in self.reply.await_args_list]
        self.assertGreater(len(messages), 1)
        self.assertTrue(all(len(text) <= 4096 for text in messages))
        self.assertTrue(all(text.startswith("<b>⛳ Rankings") for text in messages))
        self.assertEqual("".join(messages).count("Texas A&amp;M"), 200)
        self.assertTrue(all("Women’s · NCAA Division III" in text for text in messages))

    @patch("my_teams.add_team", return_value="Now following Oklahoma State")
    async def test_add_defaults_to_men(self, add):
        reply = await self.command(bot.add_command, "Oklahoma State 1")
        add.assert_called_once_with({
            "name": "Oklahoma State", "division": "NCAA Division I", "gender": "men"
        })
        self.assertIn("Men’s team selected by default", reply)
        self.assertIn("women", reply)
        for gender in ("men", "women"):
            reply = await self.command(bot.add_command, f"Oklahoma State 1 {gender}")
            self.assertEqual(add.call_args.args[0]["gender"], gender)
            self.assertNotIn("by default", reply)

    @patch("my_teams.refresh_followed_teams")
    async def test_rankings_group_by_gender_then_division_then_rank(self, refresh):
        refresh.return_value = [
            TRINITY,
            dict(TRINITY, name="Third", gender="men", ranking=14),
            dict(TRINITY, name="First", gender="men", division="NCAA Division I", ranking=21),
            dict(TRINITY, name="Second", gender="men", ranking=10),
            dict(TRINITY, name="Fourth", division="NCAA Division I", ranking=1),
        ]
        reply = await self.command(bot.rankings_command)
        labels = [
            "Men’s · NCAA Division I</b>", "First",
            "Men’s · NCAA Division III</b>", "Second", "Third",
            "Women’s · NCAA Division I</b>", "Fourth",
            "Women’s · NCAA Division III</b>", "Trinity",
        ]
        positions = [reply.index(label) for label in labels]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(reply.count("Men’s · NCAA Division III"), 1)

    async def test_teams_group_by_gender_then_division_then_name(self):
        self.collection.find.return_value = [
            TRINITY,
            dict(TRINITY, gender="men", name="Zebra", ranking=1),
            dict(TRINITY, gender="men", name="auburn", ranking=20),
            dict(TRINITY, gender="men", name="West", division="NCAA Division I"),
        ]
        reply = await self.command(bot.teams_command)
        self.assertIn("Men’s · NCAA Division III</b>\n• auburn\n• Zebra", reply)
        self.assertLess(reply.index("West"), reply.index("auburn"))
        self.assertLess(reply.index("Zebra"), reply.index("Women’s · NCAA Division III"))
        self.assertNotIn("#", reply)

    @patch("my_teams.requests.get")
    async def test_add_short_name_and_repeat(self, get):
        get.return_value.json.return_value = {
            "result": "success",
            "results": [{
                "schoolName": TRINITY["name"], "boardName": "Trinity",
                "gender": "Women", "division": TRINITY["division"], "rank": 7,
            }],
        }
        update = self.collection.update_one
        update.return_value.upserted_id = 1
        result = await self.command(bot.add_command, "Trinity D3 Women")
        self.assertIn(TRINITY["name"], result)
        self.assertIn("#7", result)
        self.assertIn("gender=Women", get.call_args.args[0])
        key = {k: TRINITY[k] for k in ("name", "division", "gender")}
        update.assert_called_once_with(key, {"$setOnInsert": dict(key, ranking=7)}, upsert=True)
        update.return_value.upserted_id = None
        result = await self.command(bot.add_command, "Trinity NCAA Division III women")
        self.assertIn("Already following", result)

    @patch("my_teams.requests.get")
    async def test_usage_and_missing_team(self, get):
        for args in ("", "1 men", "Trinity 4 men", "Trinity"):
            self.assertIn("/add", await self.command(bot.add_command, args))
        get.assert_not_called()
        get.return_value.json.return_value = {"result": "success", "results": []}
        self.assertIn("No unique", await self.command(bot.add_command, "No School NAIA men"))
        self.collection.update_one.assert_not_called()

    async def test_remove_by_name_or_narrow_with_filters(self):
        self.collection.find.return_value = [TRINITY, dict(TRINITY, _id=2, gender="men")]
        self.assertIn("Multiple", await self.command(bot.remove_command, TRINITY["name"]))
        self.collection.delete_one.assert_not_called()
        self.collection.find.return_value = [TRINITY]
        result = await self.command(bot.remove_command, "Trinity University (Texas) 3 women")
        self.assertIn("Removed", result)
        self.collection.find.assert_called_with({
            "name": {"$regex": r"Trinity\ University\ \(Texas\)", "$options": "i"},
            "division": TRINITY["division"], "gender": "women",
        })
        self.collection.delete_one.assert_called_once_with({"_id": 1})

    async def test_remove_unique_name_without_filters(self):
        self.collection.find.return_value = [TRINITY]
        await self.command(bot.remove_command, "Trinity")
        self.collection.find.assert_called_once_with({"name": {"$regex": "Trinity", "$options": "i"}})
        self.collection.delete_one.assert_called_once_with({"_id": 1})
        self.assertEqual(bot.team_args(["Trinity", "women"]), ("Trinity", None, "women"))
        self.assertEqual(bot.team_args(["Trinity", "D3"]), ("Trinity", "NCAA Division III", None))

    @patch("my_teams.lookup_ranking")
    async def test_team_and_ranking_order(self, lookup):
        self.collection.find.return_value = [TRINITY, dict(TRINITY, _id=2, name="auburn", ranking=11)]
        teams = await self.command(bot.teams_command)
        self.assertLess(teams.index("auburn"), teams.index("Trinity"))
        lookup.assert_not_called()

        def search(team):
            if team.name == "auburn":
                return SimpleNamespace(ranking=2)
            raise my_teams.requests.Timeout()

        lookup.side_effect = search
        rankings = await self.command(bot.rankings_command)
        self.assertLess(rankings.index("#2"), rankings.index("#7"))
        self.assertIn("Refresh failed", rankings)
        self.assertIn(TRINITY["name"], rankings)
        self.collection.update_one.assert_called_once_with({"_id": 2}, {"$set": {"ranking": 2}})

    @patch("my_teams.lookup_ranking")
    async def test_every_request_refreshes_and_preserves_missing_matches(self, lookup):
        self.collection.find.return_value = [TRINITY]
        lookup.side_effect = [None, SimpleNamespace(ranking=5)]
        first = await self.command(bot.rankings_command)
        self.assertIn("#7", first)
        self.assertIn("Refresh failed", first)
        self.collection.update_one.assert_not_called()
        second = await self.command(bot.rankings_command)
        self.assertIn("#5", second)
        self.assertNotIn("Refresh failed", second)
        self.assertEqual(lookup.call_count, 2)

    @patch("my_teams.requests.get")
    async def test_ranking_command_looks_up_saves_and_displays_current_rank(self, get):
        self.collection.find.return_value = [TRINITY]
        row = {
            "schoolName": TRINITY["name"],
            "division": TRINITY["division"],
            "gender": "Women",
        }
        get.return_value.json.return_value = {
            "result": "success",
            "results": [dict(row, gender="Men", rank=1), dict(row, rank=12)],
        }
        handler = next(fn for name, _, fn in bot.COMMANDS if name == "rankings")
        reply = await self.command(handler)
        query = parse_qs(urlsplit(get.call_args.args[0]).query)
        self.assertEqual(query["query"], [TRINITY["name"]])
        self.assertEqual(query["division"], [TRINITY["division"]])
        self.assertEqual(query["gender"], ["Women"])
        self.collection.update_one.assert_called_once_with(
            {"_id": TRINITY["_id"]}, {"$set": {"ranking": 12}}
        )
        self.assertIn("#12", reply)
        self.assertNotIn("#7", reply)
        self.assertNotIn("Refresh failed", reply)

    @patch("my_teams.lookup_ranking")
    async def test_refresh_does_not_reinsert_a_removed_team(self, lookup):
        self.collection.find.return_value = [TRINITY]
        lookup.return_value = SimpleNamespace(ranking=8)
        self.collection.update_one.return_value.matched_count = 0
        reply = await self.command(bot.rankings_command)
        self.assertIn("No teams", reply)
        self.collection.update_one.assert_called_once_with(
            {"_id": TRINITY["_id"]}, {"$set": {"ranking": 8}}
        )

    async def test_empty_list_and_missing_remove_args(self):
        self.collection.find.return_value = []
        for handler in (bot.teams_command, bot.rankings_command):
            self.assertIn("No teams", await self.command(handler))
        self.assertIn("/remove", await self.command(bot.remove_command))
        self.collection.delete_one.assert_not_called()

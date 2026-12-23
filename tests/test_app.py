import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app

EPIC = {"data": {"Catalog": {"searchStore": {"elements": [
    {"title": "免费大作", "productSlug": "free-game/home",
     "price": {"totalPrice": {"discountPrice": 0, "fmtPrice": {"originalPrice": "¥100"}}},
     "promotions": {"promotionalOffers": [{"promotionalOffers": [
         {"startDate": "2026-12-20T16:00:00Z", "endDate": "2026-12-27T16:00:00Z"}]}]},
     "keyImages": [{"type": "OfferImageWide", "url": "https://img/x.jpg"}]},
    {"title": "下周预告", "productSlug": "next-week",
     "price": {"totalPrice": {"discountPrice": 5000, "fmtPrice": {"originalPrice": "¥50"}}},
     "promotions": {"promotionalOffers": [], "upcomingPromotionalOffers": [
         {"promotionalOffers": [{"endDate": "2027-01-03T16:00:00Z"}]}]}},
    {"title": "常驻免费本体", "productSlug": "f2p",
     "price": {"totalPrice": {"discountPrice": 0, "fmtPrice": {"originalPrice": "0"}}},
     "promotions": {"promotionalOffers": []}},
]}}}}

STEAM = {"specials": {"items": [
    {"id": 111, "name": "Steam 限免", "final_price": 0, "original_price": 6800,
     "header_image": "https://img/s.jpg"},
    {"id": 222, "name": "打折游戏", "final_price": 1000, "original_price": 6800},
    {"id": 333, "name": "常驻免费", "final_price": 0, "original_price": 0},
]},
    "top_sellers": {"items": [{"id": 111, "name": "Steam 限免", "final_price": 0, "original_price": 6800}]}}

# GOG 真实接口结构（2026-12-23 实测）：final "$0.00" / discount "-100%"
GOG = {"products": [
    {"title": "GOG 限免", "slug": "gog_free", "coverHorizontal": "//img/g.jpg",
     "price": {"final": "$0.00", "base": "$9.99", "discount": "-100%",
               "finalMoney": {"amount": "0.00", "currency": "USD"}}},
    {"title": "GOG 打折", "slug": "gog_sale",
     "price": {"final": "$4.99", "base": "$9.99", "discount": "-50%",
               "finalMoney": {"amount": "4.99", "currency": "USD"}}},
    {"title": "GOG 常驻免费", "slug": "gog_f2p",
     "price": {"final": "$0.00", "base": "$0.00", "discount": "0%",
               "finalMoney": {"amount": "0.00", "currency": "USD"}}},
]}


class ParseTest(unittest.TestCase):
    def test_epic_only_current_free(self):
        games = app.parse_epic(EPIC)
        self.assertEqual([g["title"] for g in games], ["免费大作"])
        self.assertEqual(games[0]["url"], "https://store.epicgames.com/zh-CN/p/free-game")
        self.assertEqual(games[0]["ends_at"], "2026-12-27T16:00:00Z")

    def test_steam_free_to_keep(self):
        games = app.parse_steam(STEAM)
        self.assertEqual([g["title"] for g in games], ["Steam 限免"])  # 跨栏目去重

    def test_gog_discount_100(self):
        games = app.parse_gog(GOG)
        self.assertEqual([g["title"] for g in games], ["GOG 限免"])
        self.assertTrue(games[0]["image"].startswith("https://"))

    def test_empty_payloads(self):
        for p in (app.parse_epic, app.parse_steam, app.parse_gog):
            self.assertEqual(p({}), [])
            self.assertEqual(p(None), [])


class CollectTest(unittest.TestCase):
    def test_one_source_fails_others_survive(self):
        def fetcher(name):
            if name == "steam":
                raise OSError("boom")
            return {"epic": EPIC, "gog": GOG}[name]
        games, errors = app.collect(("epic", "steam", "gog"), fetcher)
        self.assertEqual(len(games), 2)
        self.assertIn("steam", errors)

    def test_dedupe_and_seen_store(self):
        games = app.dedupe(app.parse_epic(EPIC) * 2)
        self.assertEqual(len(games), 1)
        with tempfile.TemporaryDirectory() as d:
            store = app.SeenStore(Path(d) / "seen.json")
            self.assertEqual(len(store.filter_new(games)), 1)
            store.mark(games)
            self.assertEqual(store.filter_new(games), [])
            self.assertEqual(app.SeenStore(Path(d) / "seen.json").filter_new(games), [])

    def test_format_message(self):
        text = app.format_message(app.parse_epic(EPIC))
        self.assertIn("[Epic] 免费大作", text)
        self.assertIn("截止 2026-12-27 16:00 UTC", text)
        self.assertIn("暂无", app.format_message([]))


class NotifyTest(unittest.TestCase):
    def test_telegram_payload(self):
        captured = {}
        class Resp:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *a): pass
        def opener(req, timeout=0):
            captured["url"] = req.full_url
            captured["body"] = req.data.decode()
            return Resp()
        self.assertEqual(app.notify_telegram("hi 游戏", "TOKEN", "123", opener), 200)
        self.assertIn("botTOKEN/sendMessage", captured["url"])
        self.assertIn("chat_id=123", captured["body"])


if __name__ == "__main__":
    unittest.main()

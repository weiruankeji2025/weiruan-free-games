#!/usr/bin/env python3
"""威软科技 · 免费游戏提醒 (weiruan-free-games)

聚合 Epic / Steam / GOG 当前免费（100% 折扣或限时免费）游戏，
去重后可推送 Telegram / ntfy。零依赖（Python 标准库）。
单源失败不影响其他源；解析函数与网络分离，便于离线测试。
"""
import argparse, json, os, sys, urllib.request, urllib.parse
from datetime import datetime, timezone
from pathlib import Path

VERSION = "1.0.0"
UA = {"User-Agent": "weiruan-free-games/1.0 (+https://weiruan.org)"}
ENDPOINTS = {
    "epic": "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions?locale=zh-CN&country=CN&allowCountries=CN",
    "steam": "https://store.steampowered.com/api/featuredcategories/?cc=CN&l=schinese",
    # 按价格升序拉折扣游戏：限免（$0.00）会排在最前
    "gog": "https://catalog.gog.com/v1/catalog?limit=48&order=asc:price&productType=in:game&discounted=true",
}


def fetch_json(url, timeout=20, opener=None):
    req = urllib.request.Request(url, headers=UA)
    open_fn = opener or urllib.request.urlopen
    with open_fn(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _game(platform, title, url, original="", ends_at="", image=""):
    return {"platform": platform, "title": str(title).strip(), "url": url,
            "original_price": str(original or ""), "ends_at": str(ends_at or ""),
            "image": image or "", "id": f"{platform}:{url}"}


def parse_epic(payload):
    """Epic freeGamesPromotions：只收当前生效、折扣价为 0 的促销。"""
    out = []
    elements = (((payload or {}).get("data") or {}).get("Catalog") or {}).get("searchStore", {}).get("elements") or []
    for e in elements:
        price = ((e.get("price") or {}).get("totalPrice") or {})
        promos = ((e.get("promotions") or {}).get("promotionalOffers") or [])
        current = [o for group in promos for o in (group.get("promotionalOffers") or [])]
        if price.get("discountPrice") != 0 or not current:
            continue
        slug = e.get("productSlug") or e.get("urlSlug") or ""
        mappings = ((e.get("catalogNs") or {}).get("mappings") or [])
        if mappings and mappings[0].get("pageSlug"):
            slug = mappings[0]["pageSlug"]
        if not slug:
            continue
        slug = slug.split("/")[0]
        img = next((i.get("url", "") for i in (e.get("keyImages") or [])
                    if i.get("type") in ("OfferImageWide", "Thumbnail", "DieselStoreFrontWide")), "")
        fmt = (price.get("fmtPrice") or {}).get("originalPrice", "")
        if fmt in ("0", "0.00"):  # 部分地区接口原价回 0，不展示误导信息
            fmt = ""
        out.append(_game("Epic", e.get("title", ""), f"https://store.epicgames.com/zh-CN/p/{slug}",
                         fmt, current[0].get("endDate", ""), img))
    return out


def parse_steam(payload):
    """Steam featuredcategories：specials 中现价为 0 且原价 > 0（限免/免费保留）。"""
    out, seen = [], set()
    for section in ("specials", "top_sellers", "new_releases"):
        for item in ((payload or {}).get(section) or {}).get("items") or []:
            if item.get("final_price") != 0 or not (item.get("original_price") or 0):
                continue
            appid = item.get("id")
            if not appid or appid in seen:
                continue
            seen.add(appid)
            out.append(_game("Steam", item.get("name", ""),
                             f"https://store.steampowered.com/app/{appid}/",
                             f"{item['original_price'] / 100:.2f}（分币单位）",
                             "", item.get("header_image", "")))
    return out


def parse_gog(payload):
    """GOG catalog：price.final 为 0 / '0.00' 且有折扣的游戏。"""
    out = []
    for p in (payload or {}).get("products") or []:
        price = p.get("price") or {}
        # 实测结构：final "$0.00" / base "$9.99" / discount "-100%" / finalMoney.amount "0.00"
        final = (price.get("finalMoney") or {}).get("amount",
                price.get("finalAmount", price.get("final")))
        try:
            is_free = float(str(final).replace(",", "").replace("$", "").strip()) == 0
        except (TypeError, ValueError):
            is_free = False
        discount = price.get("discountPercentage") or p.get("discountPercentage") or 0
        if not discount and price.get("discount"):
            try:
                discount = abs(int(str(price["discount"]).replace("%", "").replace("-", "")))
            except ValueError:
                discount = 0
        if not is_free or not discount:
            continue
        slug = p.get("slug") or ""
        url = p.get("storeLink") or (f"https://www.gog.com/zh/game/{slug}" if slug else "")
        if not url:
            continue
        cover = p.get("coverHorizontal") or p.get("coverVertical") or ""
        if cover.startswith("//"):
            cover = "https:" + cover
        out.append(_game("GOG", p.get("title", ""), url,
                         price.get("baseAmount", price.get("base", "")), "", cover))
        # base 已含货币符号时原样展示
    return out


PARSERS = {"epic": parse_epic, "steam": parse_steam, "gog": parse_gog}


def dedupe(games):
    seen, out = set(), []
    for g in games:
        key = (g["platform"].lower(), g["title"].lower())
        if g["title"] and key not in seen:
            seen.add(key)
            out.append(g)
    return out


def collect(sources=("epic", "steam", "gog"), fetcher=None):
    """返回 (games, errors)；单源失败只记 error，不中断。"""
    fetcher = fetcher or (lambda name: fetch_json(ENDPOINTS[name]))
    games, errors = [], {}
    for name in sources:
        try:
            games.extend(PARSERS[name](fetcher(name)))
        except Exception as e:  # 网络/结构变化都降级
            errors[name] = f"{type(e).__name__}: {e}"
    return dedupe(games), errors


def format_message(games):
    if not games:
        return "🎮 暂无新的免费游戏。"
    lines = [f"🎮 免费游戏提醒（{len(games)} 款）"]
    for g in games:
        extra = []
        if g.get("original_price"):
            extra.append(f"原价 {g['original_price']}")
        if g.get("ends_at"):
            extra.append(f"截止 {g['ends_at'][:16].replace('T', ' ')} UTC")
        lines.append(f"\n[{g['platform']}] {g['title']}" + (f"（{'，'.join(extra)}）" if extra else "")
                     + f"\n{g['url']}")
    lines.append("\n— 威软科技 weiruan.org")
    return "\n".join(lines)


def notify_telegram(text, token, chat_id, opener=None):
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text,
                                   "disable_web_page_preview": "true"}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data, headers=UA)
    with (opener or urllib.request.urlopen)(req, timeout=20) as r:
        return r.status


def notify_ntfy(text, server, topic, opener=None):
    req = urllib.request.Request(f"{server.rstrip('/')}/{topic}", data=text.encode(),
                                 headers={**UA, "Title": "Free Games", "Tags": "video_game"}, method="POST")
    with (opener or urllib.request.urlopen)(req, timeout=20) as r:
        return r.status


class SeenStore:
    def __init__(self, path):
        self.path = Path(path)
        self.seen = set()
        if self.path.exists():
            try:
                self.seen = set(json.loads(self.path.read_text(encoding="utf-8")))
            except (ValueError, OSError):
                self.seen = set()

    def filter_new(self, games):
        return [g for g in games if g["id"] not in self.seen]

    def mark(self, games):
        self.seen.update(g["id"] for g in games)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(sorted(self.seen), ensure_ascii=False, indent=1), encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Epic/Steam/GOG 免费游戏聚合提醒 · 威软科技")
    ap.add_argument("--sources", default="epic,steam,gog", help="逗号分隔：epic,steam,gog")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--all", action="store_true", help="忽略已提醒记录，显示全部")
    ap.add_argument("--notify", action="store_true", help="推送到已配置的 TG/ntfy（仅新游戏）")
    ap.add_argument("--state", default=os.environ.get("STATE_FILE", "data/seen.json"))
    args = ap.parse_args(argv)
    sources = [s.strip().lower() for s in args.sources.split(",") if s.strip() in PARSERS]
    games, errors = collect(sources)
    store = SeenStore(args.state)
    fresh = games if args.all else store.filter_new(games)
    result = {"checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "games": fresh, "total_found": len(games), "errors": errors}
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else format_message(fresh))
    for name, err in errors.items():
        print(f"[warn] {name} 拉取失败：{err}", file=sys.stderr)
    if args.notify and fresh and not args.all:
        text = format_message(fresh)
        sent = []
        if os.environ.get("TG_BOT_TOKEN") and os.environ.get("TG_CHAT_ID"):
            notify_telegram(text, os.environ["TG_BOT_TOKEN"], os.environ["TG_CHAT_ID"]); sent.append("telegram")
        if os.environ.get("NTFY_TOPIC"):
            notify_ntfy(text, os.environ.get("NTFY_SERVER", "https://ntfy.sh"), os.environ["NTFY_TOPIC"]); sent.append("ntfy")
        if sent:
            store.mark(fresh)
            print(f"已推送：{','.join(sent)}", file=sys.stderr)
        else:
            print("[warn] 未配置 TG_BOT_TOKEN/TG_CHAT_ID 或 NTFY_TOPIC，未推送、未标记已读", file=sys.stderr)
    elif not args.all and fresh:
        store.mark(fresh)  # 本地运行即视为已提醒，避免重复刷屏；--all 不写状态
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

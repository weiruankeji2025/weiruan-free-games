# 🎮 weiruan-free-games · 免费游戏提醒

威软科技出品。聚合 **Epic / Steam / GOG** 当前限时免费（免费保留）游戏，去重后推送 **Telegram / ntfy**，不错过每一款白嫖。

零依赖（Python 3.10+ 标准库），单文件 `app.py`。

## 判定口径（重要）

只收「原价 > 0、现价 = 0」的限免，不收常驻免费本体（F2P）：

- **Epic**：官方 `freeGamesPromotions` 接口，当前生效促销且折扣价为 0（下周预告不算），带截止时间与原价
- **Steam**：商店 `featuredcategories` 特惠区现价为 0 且原价 > 0。Steam 无官方「限免」接口，免费周末试玩可能不在特惠区、可能漏报；以商店页为准
- **GOG**：目录接口现价 0 且折扣率 > 0

单源拉取失败只警告、不影响其他源；各平台公开接口结构可能变动，解析已做容错。

## 快速开始

```bash
python3 app.py                 # 查一次，打印新免费游戏（已提醒过的不重复）
python3 app.py --all           # 显示全部当前限免（忽略已提醒记录）
python3 app.py --json          # JSON 输出，方便接自己的脚本/网站
python3 app.py --sources epic,gog   # 只查指定平台
```

### 推送（Telegram / ntfy）

```bash
export TG_BOT_TOKEN=123456:ABC... TG_CHAT_ID=你的chat_id
# 或 ntfy：export NTFY_SERVER=https://ntfy.sh NTFY_TOPIC=你的主题
python3 app.py --notify        # 只推新游戏，推送成功才标记已提醒
```

未配置推送通道时 `--notify` 不会标记已读，配好后下次仍能推。

### Docker（每 6 小时自动查+推）

```bash
cp .env.example .env   # 填 TG 或 ntfy
docker compose up -d
docker compose logs -f
```

### cron（不用 Docker 时）

```bash
0 */6 * * * cd /path/to/weiruan-free-games && TG_BOT_TOKEN=... TG_CHAT_ID=... python3 app.py --notify >> free-games.log 2>&1
```

## 配置

| 环境变量 | 说明 |
|---|---|
| `TG_BOT_TOKEN` / `TG_CHAT_ID` | Telegram Bot 推送 |
| `NTFY_SERVER` / `NTFY_TOPIC` | ntfy 推送（默认服务器 `https://ntfy.sh`） |
| `STATE_FILE` | 已提醒记录，默认 `data/seen.json` |
| `INTERVAL` | Docker 模式检查间隔秒数，默认 21600（6 小时） |

## 测试

```bash
python3 -m unittest discover -s tests -v
```

离线样本覆盖三平台解析（限免/预告/F2P/打折的区分）、单源失败隔离、去重、已提醒状态、消息格式与 TG 推送载荷。真实接口可用 `python3 app.py --all` 自行验证。

## 许可

[GPL-3.0](LICENSE) · 威软科技 [weiruan.org](https://weiruan.org)

> 本项目仅聚合各平台公开信息并链接回官方商店领取，不提供游戏文件。免费活动以各平台商店页为准。

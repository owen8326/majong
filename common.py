"""資料層（唯讀）：從原本的 Google Sheet 讀取 戰績 / 東錢場地費紀錄 / 參賽者名單 / 歷屆排名。
LINE 登記、頭像更新仍由 Apps Script 負責寫入。
"""
import os
import json

import gspread
import pandas as pd
from google.oauth2.service_account import Credentials

# ---------------- 賽季設定（每季只要改這裡） ----------------
SEASON = "S4"
SEASON_LABEL = "S4 (10/01-12/31)"
SEASON_MONTHS = [(2026, 10), (2026, 11), (2026, 12)]
SPECIAL_DAYS = {
    "2026/12/31": [("🏆", "S4結算")],
    "2026/11/08": [("🍺", "S3聚餐")],
}
EXCLUDE = ["其他-1", "其他-2"]
DEFAULT_AVATAR = "https://cdn-icons-png.flaticon.com/512/847/847969.png"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]


# ---------------- 連線 ----------------
def _secret(key, default=None):
    v = os.environ.get(key)
    if v:
        return v
    try:
        import streamlit as st
        return st.secrets[key]
    except Exception:
        return default


def _creds_info():
    raw = os.environ.get("GCP_SERVICE_ACCOUNT_JSON")
    if raw:
        return json.loads(raw)
    import streamlit as st
    return dict(st.secrets["gcp_service_account"])


_client = None
_book = None


def get_client():
    global _client
    if _client is None:
        creds = Credentials.from_service_account_info(_creds_info(), scopes=SCOPES)
        _client = gspread.authorize(creds)
    return _client


def get_book():
    global _book
    if _book is None:
        _book = get_client().open_by_key(_secret("SHEET_ID"))
    return _book


def _values(name):
    try:
        ws = get_book().worksheet(name)
    except gspread.WorksheetNotFound:
        return []
    # UNFORMATTED_VALUE：日期會是序號、數字是數字，不受儲存格顯示格式影響
    return ws.get_all_values(value_render_option="UNFORMATTED_VALUE")


# ---------------- 小工具 ----------------
def _num(v, default=None):
    if isinstance(v, bool):
        return default
    if isinstance(v, (int, float)):
        x = float(v)
    else:
        try:
            x = float(str(v).replace(",", "").strip())
        except ValueError:
            return default
    return int(x) if x == int(x) else x


def _parse_dt(v):
    if v in ("", None):
        return pd.NaT
    if isinstance(v, (int, float)):
        return (pd.Timestamp("1899-12-30") + pd.to_timedelta(v, unit="D")).round("s")
    return pd.to_datetime(str(v).strip(), errors="coerce")


def tai_bonus(tai):
    if tai < 25:
        return 0
    n = int(tai // 25)
    return min(n * n * 250, 6250)


# ---------------- 讀取資料 ----------------
def get_games_df():
    """戰績：每列 = 某場某人的結果。回傳欄位 time/name/money/tai/game/date"""
    recs = []
    for r in _values("戰績"):
        if len(r) < 3:
            continue
        name = str(r[1]).strip()
        dt = _parse_dt(r[0])
        money = _num(r[2])
        if not name or pd.isna(dt) or money is None:
            continue
        tai = _num(r[3], 0) if len(r) > 3 else 0
        recs.append({"time": dt, "name": name, "money": money, "tai": tai})
    df = pd.DataFrame(recs, columns=["time", "name", "money", "tai"])
    if not df.empty:
        df["game"] = df["time"].dt.strftime("%Y/%m/%d %H:%M:%S")
        df["date"] = df["time"].dt.strftime("%Y/%m/%d")
    else:
        df["game"] = []
        df["date"] = []
    return df


def get_fees_df():
    recs = []
    for r in _values("東錢場地費紀錄"):
        if len(r) < 3:
            continue
        dt = _parse_dt(r[0])
        east, field = _num(r[1]), _num(r[2])
        if pd.isna(dt) or (east is None and field is None):
            continue
        recs.append({"game": dt.strftime("%Y/%m/%d %H:%M:%S"),
                     "east": east or 0, "field": field or 0})
    df = pd.DataFrame(recs, columns=["game", "east", "field"])
    return df


def get_ranking(games, fees):
    """回傳 (ranking_df, total_east, total_field)；支援並列排名；「其他」排在最後"""
    cols = ["name", "total", "tai", "isExcluded", "rank", "bonus"]
    east = float(fees["east"].sum()) if not fees.empty else 0
    field = float(fees["field"].sum()) if not fees.empty else 0
    if games.empty:
        return pd.DataFrame(columns=cols), east, field

    g = (games.groupby("name", sort=False)
         .agg(total=("money", "sum"), tai=("tai", "sum")).reset_index())
    g["isExcluded"] = g["name"].isin(EXCLUDE)
    normal = g[~g["isExcluded"]].sort_values("total", ascending=False, kind="stable")
    rk = pd.concat([normal, g[g["isExcluded"]]], ignore_index=True)

    ranks, cur = [], 1
    for i, t in enumerate(rk["total"]):
        if i > 0 and t != rk["total"].iloc[i - 1]:
            cur = i + 1
        ranks.append(cur)
    rk["rank"] = ranks
    rk["bonus"] = [0 if ex else tai_bonus(t) for ex, t in zip(rk["isExcluded"], rk["tai"])]
    return rk[cols], east, field


def group_games(games):
    """依場次分組：[{date:'yyyy/MM/dd HH:mm:ss', players:[{name,money}]}]"""
    out = []
    for key, g in games.groupby("game", sort=True):
        out.append({"date": key,
                    "players": [{"name": r.name_, "money": r.money} for r in
                                g.rename(columns={"name": "name_"}).itertuples()]})
    return out


def get_players():
    rows = _values("參賽者名單")
    return [str(r[0]).strip() for r in rows if r and str(r[0]).strip()]


def get_avatar_map():
    m = {}
    for r in _values("參賽者名單"):
        if not r or not str(r[0]).strip():
            continue
        url = str(r[2]).strip() if len(r) > 2 else ""
        m[str(r[0]).strip()] = url or DEFAULT_AVATAR
    return m


def get_calendar(games):
    """{date: {'count': n, 'games': {time: [{name,money,tai}]}}}"""
    cal = {}
    for r in games.itertuples():
        d = r.date
        t = r.time.strftime("%H:%M:%S")
        day = cal.setdefault(d, {"count": 0, "games": {}})
        if t not in day["games"]:
            day["games"][t] = []
            day["count"] += 1
        day["games"][t].append({"name": r.name, "money": r.money, "tai": r.tai})
    return cal


def get_season_rows():
    """歷屆排名工作表：A季 B名次 C姓名 D金額 E將數 F獎金"""
    rows = []
    for r in _values("歷屆排名")[1:]:
        if len(r) < 3:
            continue
        season, name, rank = str(r[0]).strip(), str(r[2]).strip(), _num(r[1])
        if not season or not name or rank is None:
            continue
        rows.append({
            "season": season, "rank": rank, "name": name,
            "money": _num(r[3], 0) if len(r) > 3 else 0,
            "tai": _num(r[4], 0) if len(r) > 4 else 0,
            "bonus": _num(r[5], 0) if len(r) > 5 else 0,
        })
    return pd.DataFrame(rows, columns=["season", "rank", "name", "money", "tai", "bonus"])


# ---------------- 分析 ----------------
def _rank_with_ties(players):
    s = sorted(players, key=lambda p: -p["money"])
    out, cur = [], 1
    for i, p in enumerate(s):
        if i > 0 and p["money"] != s[i - 1]["money"]:
            cur = i + 1
        out.append({**p, "rank": cur})
    return out


def radar_stats(player, matches):
    total = win = r1 = r2 = rsl = rl = 0
    for game in matches:
        if not any(p["name"] == player for p in game["players"]):
            continue
        total += 1
        ranked = _rank_with_ties(game["players"])
        me = next(p for p in ranked if p["name"] == player)
        if me["money"] > 0:
            win += 1
        max_rank = ranked[-1]["rank"]
        second_last = max_rank - 1 if max_rank - 1 >= 2 else 2
        if me["rank"] == 1:
            r1 += 1
        if me["rank"] == 2:
            r2 += 1
        if me["rank"] == max_rank:
            rl += 1
        if me["rank"] == second_last and max_rank > 2:
            rsl += 1
    pct = lambda x: round(x / total * 100, 1) if total else 0
    return {"total": total, "win_rate": pct(win), "first": pct(r1), "second": pct(r2),
            "second_last": pct(rsl), "last": pct(rl)}


def rival_stats(target, matches):
    stats, total, win, lose = {}, 0, 0, 0
    for game in matches:
        me = next((p for p in game["players"] if p["name"] == target), None)
        if not me:
            continue
        total += 1
        if me["money"] > 0:
            win += 1
        elif me["money"] < 0:
            lose += 1
        for p in game["players"]:
            if p["name"] == target:
                continue
            s = stats.setdefault(p["name"], {"times": 0, "win": 0, "diff": 0})
            s["times"] += 1
            if me["money"] > p["money"]:
                s["win"] += 1
            s["diff"] += me["money"] - p["money"]
    rivals = [{"name": n, "times": s["times"],
               "win_rate": round(s["win"] / s["times"] * 100), "diff": s["diff"]}
              for n, s in stats.items()]
    nemesis = min((r for r in rivals if r["diff"] < 0), key=lambda r: r["diff"], default=None)
    atm = max((r for r in rivals if r["diff"] > 0), key=lambda r: r["diff"], default=None)
    rivals.sort(key=lambda r: -r["times"])
    return {"total": total, "win": win, "lose": lose,
            "rivals": rivals, "nemesis": nemesis, "atm": atm}

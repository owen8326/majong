import calendar as pycal
import html

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import common as C

st.set_page_config(page_title=f"南摩會館麻將盃 {C.SEASON}", page_icon="🀄", layout="centered")

st.markdown("""
<style>
.block-container{max-width:820px;padding-top:1rem}
.cards{display:flex;flex-wrap:wrap;justify-content:center;gap:12px}
.card{box-sizing:border-box;width:150px;padding:14px 8px;background:#fff;border:1px solid #e3ebe8;
  border-radius:16px;box-shadow:0 4px 16px rgba(31,111,92,.10);text-align:center;color:#222}
.card.r1{border-top:4px solid #e6b800;background:linear-gradient(#fff8dc,#fff 55%)}
.card.r2{border-top:4px solid #aab4ba}
.card.r3{border-top:4px solid #cd8b4f}
.card img{width:52px;height:52px;border-radius:50%;object-fit:cover;border:3px solid #e6f2ee;
  box-shadow:0 2px 6px rgba(0,0,0,.12);margin-bottom:5px}
.card .nm{font-weight:bold;font-size:15px;margin-bottom:4px;word-break:break-all}
.card .mo{font-size:22px;font-weight:900}
.card .ta{font-size:12px;color:#888}
.card .bo{font-size:12px;font-weight:bold;color:#ff9800;margin-top:3px}
.summary{margin:24px auto 0;width:fit-content;max-width:95%;padding:10px 20px;text-align:center;
  border:1px solid #c9a227;border-radius:14px;background:#fff6d6;color:#5c4a00;line-height:1.8;font-weight:bold}
.mc{display:flex;flex-wrap:wrap;justify-content:center;gap:15px}
.sc{width:290px;border:1px solid #ddd;border-radius:10px;padding:12px;background:#fff;
  box-shadow:0 2px 6px rgba(0,0,0,.08);color:#222}
.sc .t{font-size:18px;font-weight:bold;margin-bottom:8px}
.sc .row{display:flex;justify-content:space-between;align-items:center;gap:8px;
  padding:5px 0;border-bottom:1px dashed #eee;font-size:14px}
.tag{margin-left:6px;font-size:11px;font-weight:bold;color:#8a6d00;background:#fff6d6;
  border:1px solid #e6c04a;border-radius:999px;padding:1px 7px;white-space:nowrap}
table.cal{width:100%;border-collapse:collapse;table-layout:fixed;margin-bottom:6px}
table.cal th{background:#f1f1f1;padding:6px;font-size:14px}
table.cal td{border:1px solid #ddd;height:62px;vertical-align:top;padding:3px;font-size:12px;background:#fff;color:#222}
.dot1{color:#2196F3}.dot2{color:#4CAF50}.dot3{color:#FFC107}.dot4{color:#F44336}
.sp{font-size:10px;color:#d35400;font-weight:bold}
</style>
""", unsafe_allow_html=True)

esc = html.escape


def money_color(v):
    return "#27ae60" if v > 0 else "#e74c3c" if v < 0 else "#666"


def sign(v):
    return f"{'+' if v > 0 else ''}{v:g}"


# ---------------- 資料載入（快取 60 秒） ----------------
@st.cache_data(ttl=60, show_spinner="資料處理中...")
def load():
    games = C.get_games_df()
    fees = C.get_fees_df()
    ranking, east, field = C.get_ranking(games, fees)
    return {
        "games": games, "fees": fees, "ranking": ranking, "east": east, "field": field,
        "avatars": C.get_avatar_map(), "matches": C.group_games(games),
        "calendar": C.get_calendar(games), "seasons": C.get_season_rows(),
    }


D = load()
games, ranking, matches = D["games"], D["ranking"], D["matches"]

# ---------------- 標題 ----------------
st.image("https://cdn.jsdelivr.net/gh/owen8326/majong-icon@main/banner.svg", use_container_width=True)
st.markdown(f"<h3 style='text-align:center'>{C.SEASON_LABEL}</h3>", unsafe_allow_html=True)
st.markdown("<div style='text-align:center;color:#666;font-weight:bold'>🏆 戰績排行榜</div>",
            unsafe_allow_html=True)
if st.button("🔄 重新整理資料"):
    st.cache_data.clear()
    st.rerun()

# ---------------- 排行榜卡片 ----------------
if ranking.empty:
    st.info("目前還沒有戰績")
else:
    parts = ['<div class="cards">']
    for r in ranking.itertuples():
        if r.isExcluded:
            medal = "👤 "
        else:
            medal = {1: "🥇 ", 2: "🥈 ", 3: "🥉 "}.get(r.rank, f"「{r.rank}」")
        cls = f"r{r.rank}" if (not r.isExcluded and r.rank <= 3) else ""
        bonus = "" if r.isExcluded else f'<div class="bo">🎁 將數獎金：{r.bonus} 元</div>'
        parts.append(
            f'<div class="card {cls}"><img src="{esc(D["avatars"].get(r.name, C.DEFAULT_AVATAR))}">'
            f'<div class="nm">{medal}{esc(r.name)}</div>'
            f'<div class="mo" style="color:{money_color(r.total)}">{sign(r.total)}</div>'
            f'<div class="ta">將數：{r.tai:g}</div>{bonus}</div>')
    parts.append("</div>")
    parts.append(f'<div class="summary"><div>💰 總東錢(含報名費與上季餘額)：{D["east"]:,.0f} 元</div>'
                 f'<div>🏠 總場地費：{D["field"]:,.0f} 元</div></div>')
    st.markdown("".join(parts), unsafe_allow_html=True)

# ---------------- 選手分析：趨勢 / 能力表 ----------------
st.divider()
st.subheader("📊 選手分析")
names = list(ranking["name"]) if not ranking.empty else []
if names:
    who = st.selectbox("選擇選手", names, key="who")
    tab_trend, tab_radar = st.tabs(["📊 趨勢", "🀄 能力表"])

    with tab_trend:
        mine = games[games["name"] == who].sort_values("time", kind="stable")
        if mine.empty:
            st.info(f"{who} 尚無戰績紀錄")
        else:
            cum = mine["money"].cumsum()
            fig = go.Figure(go.Scatter(
                x=mine["time"].dt.strftime("%m/%d %H:%M"), y=cum, mode="lines+markers",
                line=dict(color="#8e44ad", width=2, dash="dot", shape="spline"),
                hovertemplate="%{x}<br>累積 %{y}<extra></extra>"))
            fig.add_hline(y=0, line_color="#ff0000", line_width=1)
            fig.update_layout(title=f"戰績累積趨勢：{who}", height=380,
                              margin=dict(l=10, r=10, t=50, b=10),
                              xaxis=dict(type="category", tickangle=-45))
            st.plotly_chart(fig, use_container_width=True)

    with tab_radar:
        s = C.radar_stats(who, matches)
        st.caption(f"總場數：{s['total']} 場 ｜ 勝率：{s['win_rate']}%")
        labels = [f"🥇 第一名 ({s['first']}%)", f"🥈 第二名 ({s['second']}%)",
                  f"📉 倒數第二 ({s['second_last']}%)", f"💀 倒數第一 ({s['last']}%)"]
        vals = [s["first"], s["second"], s["second_last"], s["last"]]
        fig = go.Figure(go.Scatterpolar(
            r=vals + vals[:1], theta=labels + labels[:1], fill="toself",
            line=dict(color="rgba(155,89,182,1)"), fillcolor="rgba(155,89,182,0.2)"))
        fig.update_layout(polar=dict(radialaxis=dict(range=[0, max(50, max(vals) + 5)])),
                          showlegend=False, height=380, margin=dict(l=60, r=60, t=30, b=30))
        st.plotly_chart(fig, use_container_width=True)

# ---------------- 動態排行演變 ----------------
st.divider()
with st.expander("🎬 觀看賽季動態排行演變"):
    g = games[~games["name"].isin(C.EXCLUDE)]
    if g.empty:
        st.info("暫無足夠數據生成動畫")
    else:
        piv = (g.pivot_table(index="game", columns="name", values="money", aggfunc="sum")
               .sort_index().fillna(0).cumsum())
        all_players = list(piv.columns)
        palette = px.colors.qualitative.Dark24
        color = {p: palette[i % len(palette)] for i, p in enumerate(all_players)}
        last = piv.iloc[-1].sort_values(ascending=False)

        mode = st.radio("顯示", ["全部", "只看前五名", "自選"], horizontal=True)
        if mode == "全部":
            players = all_players
        elif mode == "只看前五名":
            players = list(last.index[:5])
        else:
            players = st.multiselect("選擇選手", all_players, default=list(last.index[:3]))

        if players:
            n = len(piv)
            xs = list(range(n))
            step = max(1, n // 8)
            ymin = min(0, piv[players].min().min())
            ymax = piv[players].max().max()
            pad = max(50, (ymax - ymin) * 0.1)

            def traces(k):
                return [go.Scatter(x=xs[:k + 1], y=piv[p].iloc[:k + 1], name=p, mode="lines+markers",
                                   line=dict(color=color[p], width=2.5), marker=dict(size=4),
                                   text=list(piv.index[:k + 1]),
                                   hovertemplate="%{text}<br>" + p + "：%{y}<extra></extra>")
                        for p in players]

            fig = go.Figure(data=traces(0),
                            frames=[go.Frame(data=traces(k), name=str(k)) for k in range(n)])
            fig.update_layout(
                height=520, margin=dict(l=10, r=10, t=20, b=10),
                xaxis=dict(range=[-0.5, n - 0.5], tickvals=xs[::step],
                           ticktext=[piv.index[i][5:10] for i in xs[::step]]),
                yaxis=dict(range=[ymin - pad, ymax + pad], zeroline=True, zerolinecolor="#e74c3c"),
                legend=dict(orientation="h", y=-0.35),
                updatemenus=[dict(type="buttons", x=0, y=-0.12, direction="left", buttons=[
                    dict(label="▶ 播放", method="animate", args=[None, {
                        "frame": {"duration": 800, "redraw": True}, "fromcurrent": True,
                        "transition": {"duration": 300}}]),
                    dict(label="⏸ 暫停", method="animate", args=[[None], {
                        "frame": {"duration": 0, "redraw": False}, "mode": "immediate"}]),
                ])],
                sliders=[dict(x=0.2, len=0.8, y=-0.1, currentvalue=dict(prefix="📅 "), steps=[
                    dict(method="animate", label=piv.index[k][5:10],
                         args=[[str(k)], {"mode": "immediate", "frame": {"duration": 0, "redraw": True}}])
                    for k in range(n)])])
            st.plotly_chart(fig, use_container_width=True)

# ---------------- 賽季月曆 ----------------
st.divider()
with st.expander("📅 賽季戰績月曆"):
    cal = D["calendar"]
    for year, month in C.SEASON_MONTHS:
        st.markdown(f"**{year} 年 {month} 月**")
        rows = ['<table class="cal"><tr>' + "".join(f"<th>{d}</th>" for d in "日一二三四五六") + "</tr>"]
        for week in pycal.Calendar(firstweekday=6).monthdayscalendar(year, month):
            rows.append("<tr>")
            for d in week:
                if d == 0:
                    rows.append("<td></td>")
                    continue
                key = f"{year}/{month:02d}/{d:02d}"
                cnt = cal.get(key, {}).get("count", 0)
                dots = f'<div class="dot{min(cnt, 4)}">{"●" * min(cnt, 4)}</div>' if cnt else ""
                sp = "".join(f'<div class="sp">{i}{t}</div>' for i, t in C.SPECIAL_DAYS.get(key, []))
                rows.append(f"<td><b>{d}</b>{dots}{sp}</td>")
            rows.append("</tr>")
        rows.append("</table>")
        st.markdown("".join(rows), unsafe_allow_html=True)

    if cal:
        day = st.selectbox("查看某天戰績", sorted(cal.keys(), reverse=True))
        for i, (t, plist) in enumerate(sorted(cal[day]["games"].items()), 1):
            st.markdown(f"**🀄 第{i}場（時間：{t}）**")
            for p in plist:
                st.markdown(f"{p['name']} :{'green' if p['money'] > 0 else 'red' if p['money'] < 0 else 'gray'}"
                            f"[**{sign(p['money'])}**] {p['tai']:g}將")

# ---------------- 比賽規則 ----------------
with st.expander("📜 查看比賽規則"):
    st.markdown("""
### 🀄 南摩會館麻將盃比賽規則
#### 📌 基本規則
1. 報名費每人250元，報名無人數限制
2. 東錢無上限，自摸收40元，流局每人收10元
3. 出席率每季要滿18將才有聚餐與獎金權利
4. 前三名需接受挑戰權，其他人發起挑戰不可抗戰，如當下無法參戰需馬上安排時間比賽
5. 牌桌上只要有兩位參賽者就需視同比賽，參照比賽規則
6. 開放非參賽者湊咖
7. 場地費每將100元給場主

#### 📌 遊戲規則
1. 100/20
2. 自摸不可敲到
3. 喊碰不碰(卡啦碰)要給要摸牌/吃牌的人1台
4. 有雙響/三響
5. 有骰規(幾個數字一樣加幾台, 全紅加3台, 黑豹台數3倍, 紅豹台數4倍)
6. 可喊蓋牌/聽牌多一台，但不可換牌，不可暗槓跟過水
7. 莊家詐糊下莊，其他家詐糊莊家連莊
8. 剩下最後一手暗槓要打開

#### 🏆 積分/金額排名獎金
| 名次 | 獎金 |
|---|---|
| 🥇 第一名 | 3000 元 |
| 🥈 第二名 | 2000 元 |
| 🥉 第三名 | 1000 元 |
| 📉 倒數第三名 | 300 元 |
| 📉 倒數第二名 | 800 元 |
| 💀 倒數第一名 | 1500 元 |

#### 🏆 將數獎金
| 累積將數 | 獎金 |
|---|---|
| 25～49 | 250 元 |
| 50～74 | 1000 元 |
| 75～99 | 2250 元 |
| 100～124 | 4000 元 |
| 125 將以上 | 6250 元 |
""")


# ---------------- 歷屆排名 ----------------
def bonus_tag(b):
    return f'<span class="tag">🎁 {int(b):,}</span>' if b and b > 0 else ""


def icon_of(r):
    return {1: "🥇", 2: "🥈", 3: "🥉"}.get(r, f"{r}.")


def tie_rank(df, col):
    ranks, cur = [], 1
    vals = list(df[col])
    for i, v in enumerate(vals):
        if i > 0 and v != vals[i - 1]:
            cur = i + 1
        ranks.append(cur)
    return ranks


with st.expander("🏆 顯示歷屆排名"):
    sdf = D["seasons"]
    if sdf.empty:
        st.info("沒有歷屆資料")
    else:
        order = sorted(sdf["season"].unique(), key=lambda s: int("".join(c for c in s if c.isdigit()) or 0))
        cards = ['<div class="mc">']
        for s in order:
            part = sdf[sdf["season"] == s].sort_values("money", ascending=False, kind="stable").reset_index(drop=True)
            part["tr"] = tie_rank(part, "money")
            cards.append(f'<div class="sc"><div class="t">🏆 {esc(s)}</div>')
            for r in part.itertuples():
                cards.append(
                    f'<div class="row"><span style="width:30px">{icon_of(r.tr)}</span>'
                    f'<span style="flex:1;text-align:left">{esc(r.name)}{bonus_tag(r.bonus)}</span>'
                    f'<span style="color:#666;font-size:12px">{r.tai:g} 將</span>'
                    f'<b style="color:{money_color(r.money)}">{r.money:g}</b></div>')
            cards.append("</div>")
        # 總賽季排名
        tot = (sdf.groupby("name", sort=False)[["money", "tai", "bonus"]].sum()
               .sort_values("money", ascending=False, kind="stable").reset_index())
        tot["tr"] = tie_rank(tot, "money")
        cards.append('<div class="sc"><div class="t">👑 總賽季排名</div>')
        for r in tot.itertuples():
            cards.append(
                f'<div class="row"><span style="width:30px">{icon_of(r.tr)}</span>'
                f'<span style="flex:1;text-align:left">{esc(r.name)}{bonus_tag(r.bonus)}</span>'
                f'<span style="color:#666;font-size:12px">{r.tai:g} 將</span>'
                f'<b style="color:{money_color(r.money)}">{r.money:g}</b></div>')
        cards.append("</div></div>")
        st.markdown("".join(cards), unsafe_allow_html=True)

# ---------------- 宿敵分析 ----------------
st.divider()
st.subheader("🎯 參賽者宿敵分析")
rival_names = sorted({p["name"] for m in matches for p in m["players"] if p["name"] not in C.EXCLUDE})
target = st.selectbox("請選擇參賽者", ["-- 請選擇 --"] + rival_names)
if target != "-- 請選擇 --":
    rs = C.rival_stats(target, matches)
    if rs["total"] == 0:
        st.info(f"{target} 尚無任何對戰歷史紀錄")
    else:
        st.markdown(f"**📊 總計參賽：{rs['total']} 場 ｜ 勝：{rs['win']} 場 ｜ 敗：{rs['lose']} 場**")
        c1, c2 = st.columns(2)
        n, a = rs["nemesis"], rs["atm"]
        with c1:
            st.error(f"⚔️ **頭號剋星：{n['name'] if n else '暫無'}**" +
                     (f"\n\n共同對戰 {n['times']} 場，相對損益：{n['diff']:g}" if n else "\n\n尚無壓制你的對手"))
        with c2:
            st.success(f"💰 **專屬提款機：{a['name'] if a else '暫無'}**" +
                       (f"\n\n共同對戰 {a['times']} 場，相對損益：+{a['diff']:g}" if a else "\n\n尚無提款機對手"))
        st.dataframe(pd.DataFrame([{"對手": r["name"], "場數": r["times"], "勝率%": r["win_rate"],
                                    "相對損益": r["diff"]} for r in rs["rivals"]]),
                     hide_index=True, use_container_width=True)

# ---------------- 歷程比賽紀錄 ----------------
st.divider()
with st.expander("📂 顯示歷程比賽紀錄"):
    if games.empty:
        st.info("尚無比賽紀錄")
    else:
        h = games.merge(D["fees"].groupby("game", as_index=False)[["east", "field"]].sum(),
                        on="game", how="left").fillna({"east": 0, "field": 0})
        h = h.sort_values("time", ascending=False, kind="stable").reset_index(drop=True)
        first = ~h["game"].duplicated()
        out = pd.DataFrame({
            "日期": h["date"], "姓名": h["name"], "金額": h["money"], "將數": h["tai"],
            "東錢": [f"💰 {e:g}" if f else "" for e, f in zip(h["east"], first)],
            "場地費": [f"🏠 {e:g}" if f else "" for e, f in zip(h["field"], first)],
        })
        st.dataframe(out, hide_index=True, use_container_width=True, height=500)

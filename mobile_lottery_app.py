import streamlit as st
from wheel_engine import (
    GAME_CONFIGS,
    auto_tune_parameters,
    build_wheeled_tickets,
    compute_pools_for_history,
    compute_top_bonuses,
    fetch_live_draws_core,
    parse_manual_draws,
    run_walk_forward_backtest,
)

st.set_page_config(
    page_title="LotteryWheel Pro",
    page_icon="🎱",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.2rem; padding-bottom: 2rem; padding-left: 1rem; padding-right: 1rem; }
    .ticket-card { background-color: #1e2130; border: 1px solid #31364f; border-radius: 10px; padding: 12px 14px; margin-bottom: 10px; font-family: 'Courier New', monospace; }
    .ball-num { display: inline-block; background-color: #ffffff; color: #111111; font-weight: bold; border-radius: 50%; width: 32px; height: 32px; line-height: 32px; text-align: center; margin-right: 5px; font-size: 15px; }
    .bonus-num { display: inline-block; background-color: #e63946; color: #ffffff; font-weight: bold; border-radius: 50%; width: 32px; height: 32px; line-height: 32px; text-align: center; margin-left: 6px; font-size: 15px; }
    .meta-line { color: #a0a8c0; font-size: 12px; margin-top: 6px; }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(ttl=900, show_spinner=False)
def fetch_live_draws(game_name):
    return fetch_live_draws_core(game_name)


st.markdown("### 🎱 LotteryWheel Mobile")

game_name = st.segmented_control(
    "Select Lottery",
    options=["Powerball", "Mega Millions", "Florida Lotto"],
    default="Powerball",
    label_visibility="collapsed",
)
if not game_name:
    game_name = "Powerball"

cfg = GAME_CONFIGS[game_name]

state_key = f"custom_draws_{game_name}"
if state_key not in st.session_state:
    st.session_state[state_key] = []

live_draws, is_live = fetch_live_draws(game_name)
draw_history = st.session_state[state_key] + live_draws

latest_nums = " ".join(f"{x:02d}" for x in draw_history[0][0])
latest_b = f" [{draw_history[0][1]:02d}]" if draw_history[0][1] else ""
status_badge = "🟢 LIVE" if (is_live or st.session_state[state_key]) else "🟠 OFFLINE"
st.caption(f"{status_badge} | Latest: **{latest_nums}{latest_b}** ({len(draw_history)} draws)")

# Initialize per-game widget defaults
defaults = {
    f"win_{game_name}": cfg["default_window"],
    f"tkt_{game_name}": cfg["default_tickets"],
    f"hot_{game_name}": cfg["default_hot"],
    f"warm_{game_name}": cfg["default_warm"],
    f"cold_{game_name}": cfg["default_cold"],
    f"cmode_{game_name}": "due",
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

# Quick Presets + Auto-Tune + Refresh
p_col1, p_col2, p_col3, p_col4, p_col5 = st.columns(5)
if p_col1.button("13d", use_container_width=True):
    st.session_state[f"win_{game_name}"] = 13
if p_col2.button("26d", use_container_width=True):
    st.session_state[f"win_{game_name}"] = 26
if p_col3.button("52d", use_container_width=True):
    st.session_state[f"win_{game_name}"] = 52
if p_col4.button("✨ Tune", use_container_width=True):
    tuned = auto_tune_parameters(cfg, draw_history, st.session_state[f"tkt_{game_name}"], bt_draws=13)
    if tuned:
        st.session_state[f"win_{game_name}"] = tuned["window"]
        st.session_state[f"hot_{game_name}"] = tuned["hot"]
        st.session_state[f"warm_{game_name}"] = tuned["warm"]
        st.session_state[f"cold_{game_name}"] = tuned["cold"]
        st.session_state[f"cmode_{game_name}"] = tuned["cold_mode"]
        st.session_state[f"tune_msg_{game_name}"] = (
            f"Tuned to Win={tuned['window']} | {tuned['hot']}H-{tuned['warm']}W-{tuned['cold']}C "
            f"({tuned['cold_mode']}) -> {tuned['summary']['hits_3plus']}/13 3+ hits, "
            f"${tuned['summary']['total_prize']:.0f} est. return"
        )
        st.rerun()
if p_col5.button("🔄", use_container_width=True):
    fetch_live_draws.clear()
    st.rerun()

if f"tune_msg_{game_name}" in st.session_state:
    st.info(st.session_state.pop(f"tune_msg_{game_name}"))

c1, c2, c3 = st.columns([1, 1, 1.2])
window_size = c1.number_input("Window", min_value=5, max_value=75, key=f"win_{game_name}")
num_tickets = c2.number_input("Tickets", min_value=1, max_value=50, key=f"tkt_{game_name}")
cold_mode = c3.selectbox(
    "Cold Sort",
    options=["due", "sleeper"],
    format_func=lambda x: "Due (Min Skip)" if x == "due" else "Sleeper (Max Skip)",
    key=f"cmode_{game_name}",
)

p1, p2, p3 = st.columns(3)
h_req = p1.number_input("Hot", min_value=1, max_value=18, key=f"hot_{game_name}")
w_req = p2.number_input("Warm", min_value=1, max_value=18, key=f"warm_{game_name}")
c_req = p3.number_input("Cold", min_value=1, max_value=12, key=f"cold_{game_name}")

freq, skips, hot_pool, warm_pool, cold_pool = compute_pools_for_history(
    cfg, draw_history, window_size, cold_mode=cold_mode
)
chosen_hot = hot_pool[:h_req]
chosen_warm = warm_pool[:w_req]
chosen_cold = cold_pool[:c_req]
top_bonuses, _, _ = compute_top_bonuses(cfg, draw_history, window_size, top_n=3)

with st.expander("📊 View Hot / Warm / Cold Pools & Manual Entry"):
    st.markdown(f"**Hot ({len(hot_pool)} avail):** {chosen_hot}")
    st.markdown(f"**Warm ({len(warm_pool)} avail):** {chosen_warm}")
    st.markdown(f"**Cold ({len(cold_pool)} avail):** {chosen_cold}")
    if top_bonuses:
        st.markdown(f"**Top {cfg['bonus_name']}:** {top_bonuses}")

    st.divider()
    raw_paste = st.text_area(
        "Paste Recent Draws (Newest first, one per line):",
        placeholder="e.g. 09 44 49 51 68 04",
        height=80,
        key=f"paste_{game_name}",
    )
    if st.button("Add Manual Draws", use_container_width=True):
        parsed = parse_manual_draws(cfg, raw_paste)
        if parsed:
            st.session_state[state_key] = parsed + st.session_state[state_key]
            st.success(f"Added {len(parsed)} draws!")
            st.rerun()
        else:
            st.warning("No valid draws found.")

b1, b2 = st.columns(2)
gen_clicked = b1.button("🎟️ Generate Wheel", type="primary", use_container_width=True)
bt_clicked = b2.button("📈 Backtest 13", use_container_width=True)

if gen_clicked or f"last_wheel_{game_name}" not in st.session_state:
    tickets, pool, quotas = build_wheeled_tickets(
        cfg, skips, chosen_hot, chosen_warm, chosen_cold, num_tickets
    )
    st.session_state[f"last_wheel_{game_name}"] = (tickets, pool, quotas)

if bt_clicked:
    bt_draws = 13
    if len(draw_history) < window_size + bt_draws:
        st.error(f"Need at least {window_size + bt_draws} draws to backtest.")
    else:
        st.subheader(f"📈 {bt_draws}-Draw Backtest ({game_name})")
        bt = run_walk_forward_backtest(
            cfg, draw_history, window_size, h_req, w_req, c_req, num_tickets,
            bt_draws=bt_draws, cold_mode=cold_mode,
        )

        m1, m2, m3 = st.columns(3)
        m1.metric("Avg Pool Capture", f"{bt['avg_pool_capture']:.1f} balls")
        m2.metric("3+ Number Hits", f"{bt['hits_3plus']} / {bt_draws}")
        m3.metric("Est. Return", f"${bt['total_prize']:.0f}")

        rows_md = []
        for r in bt["rows"]:
            act_str = " ".join(f"{x:02d}" for x in r["actual_main"])
            b_str = f" [{r['actual_bonus']:02d}]" if r["actual_bonus"] else ""
            badge = "🔥" if r["max_tkt_hit"] >= 4 else ("✅" if r["max_tkt_hit"] == 3 else "")
            if r["bonus_matched"]:
                badge += "🎯"
            rows_md.append(
                f"| `-{r['offset']:02d}` | `{act_str}{b_str}` | {r['pool_hits']}/{len(r['actual_main'])} | **{r['max_tkt_hit']}** {badge} |"
            )

        table_header = "| Draw | Winning Numbers | Pool | Best |\n| :--- | :--- | :---: | :---: |\n"
        st.markdown(table_header + "\n".join(rows_md))
else:
    tickets, pool, quotas = st.session_state[f"last_wheel_{game_name}"]
    covered = len({b for t in tickets for b in t})
    st.caption(f"Quota: **{quotas[0]}H / {quotas[1]}W / {quotas[2]}C** | Coverage: **{covered}/{len(pool)}** balls")

    for idx, t in enumerate(tickets, 1):
        balls_html = "".join(f'<span class="ball-num">{x:02d}</span>' for x in t)
        bonus_html = ""
        if cfg["bonus_balls"] > 0 and top_bonuses:
            bb = top_bonuses[(idx - 1) % len(top_bonuses)]
            bonus_html = f'<span class="bonus-num">{bb:02d}</span>'

        l_sum = sum(t)
        odds = sum(1 for x in t if x % 2 != 0)
        evens = len(t) - odds
        h_cnt = sum(1 for x in t if x in chosen_hot)
        w_cnt = sum(1 for x in t if x in chosen_warm)
        c_cnt = sum(1 for x in t if x in chosen_cold)

        st.markdown(
            f"""
            <div class="ticket-card">
                <div><strong style="color:#8d99ae; margin-right:8px;">#{idx:02d}</strong>{balls_html}{bonus_html}</div>
                <div class="meta-line">Sum: {l_sum:03d} &nbsp;|&nbsp; Odd/Even: {odds}/{evens} &nbsp;|&nbsp; H/W/C: {h_cnt}-{w_cnt}-{c_cnt}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
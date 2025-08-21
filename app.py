# app.py
import sqlite3, os
from datetime import date
import pandas as pd
import streamlit as st

DB_PATH = "medals.db"

MEDAL_TO_POINTS = {
    "Gold": 3,
    "Silver": 2,
    "Bronze": 1,
    "Participant": 0,
}

# ---------- DB ----------
def get_conn():
    return sqlite3.connect(DB_PATH, check_same_thread=False)

def init_db():
    with get_conn() as conn:
        c = conn.cursor()
        c.execute("""CREATE TABLE IF NOT EXISTS athletes(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            age INTEGER,
            belt TEXT,
            division TEXT,
            team TEXT
        );""")
        c.execute("""CREATE TABLE IF NOT EXISTS competitions(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            date TEXT NOT NULL,
            location TEXT
        );""")
        c.execute("""CREATE TABLE IF NOT EXISTS results(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            athlete_id INTEGER NOT NULL,
            competition_id INTEGER NOT NULL,
            event TEXT,
            medal TEXT,
            points INTEGER,
            FOREIGN KEY(athlete_id) REFERENCES athletes(id),
            FOREIGN KEY(competition_id) REFERENCES competitions(id)
        );""")
        conn.commit()

def df(query, params=()):
    with get_conn() as conn:
        return pd.read_sql_query(query, conn, params=params)

def exec_sql(query, params=()):
    with get_conn() as conn:
        conn.execute(query, params)
        conn.commit()

# ---------- UI ----------
st.set_page_config(page_title="Dojo Medal Tracker", page_icon="🥋", layout="wide")
init_db()

st.title("🥋 Dojo Medal Tracker")

tabs = st.tabs(["➕ Add Data", "🏅 Enter Results", "📊 Leaderboard", "📤 Import/Export"])

# ---------- Add Data ----------
with tabs[0]:
    st.subheader("Add Athlete")
    col1, col2, col3 = st.columns(3)
    with col1:
        a_name = st.text_input("Name*")
        a_age  = st.number_input("Age", min_value=0, max_value=120, value=12)
    with col2:
        a_belt = st.text_input("Belt (e.g., Green, Black)")
        a_div  = st.text_input("Division (e.g., 10-12 Kata)")
    with col3:
        a_team = st.text_input("Team (optional)")
        st.write("")
        if st.button("Add Athlete", type="primary", use_container_width=True, disabled=(not a_name.strip())):
            exec_sql("INSERT INTO athletes(name, age, belt, division, team) VALUES(?,?,?,?,?)",
                     (a_name.strip(), a_age, a_belt.strip(), a_div.strip(), a_team.strip()))
            st.success(f"Athlete added: {a_name}")

    st.divider()
    st.subheader("Add Competition")
    colA, colB, colC = st.columns(3)
    with colA:
        c_name = st.text_input("Competition Name*")
    with colB:
        c_date = st.date_input("Date", value=date.today())
    with colC:
        c_loc  = st.text_input("Location")
        st.write("")
        if st.button("Add Competition", use_container_width=True, disabled=(not c_name.strip())):
            exec_sql("INSERT INTO competitions(name, date, location) VALUES(?,?,?)",
                     (c_name.strip(), c_date.isoformat(), c_loc.strip()))
            st.success(f"Competition added: {c_name} ({c_date})")

    st.divider()
    st.subheader("Roster & Events")
    st.caption("Quick view of athletes and competitions currently in the system.")
    st.dataframe(df("SELECT id, name, age, belt, division, team FROM athletes ORDER BY name"))
    st.dataframe(df("SELECT id, name, date, location FROM competitions ORDER BY date DESC"))

# ---------- Enter Results ----------
with tabs[1]:
    st.subheader("Record Result")
    athletes = df("SELECT id, name FROM athletes ORDER BY name")
    comps = df("SELECT id, name, date FROM competitions ORDER BY date DESC")

    if athletes.empty or comps.empty:
        st.info("Add at least one athlete and one competition first.")
    else:
        a_map = dict(zip(athletes["name"], athletes["id"]))
        c_map = dict(zip((comps["name"] + " (" + comps["date"] + ")"), comps["id"]))

        col1, col2 = st.columns(2)
        with col1:
            a_choice = st.selectbox("Athlete", list(a_map.keys()))
            event = st.text_input("Event (e.g., Kata, Kumite -70kg)")
        with col2:
            c_choice = st.selectbox("Competition", list(c_map.keys()))
            medal = st.selectbox("Medal", list(MEDAL_TO_POINTS.keys()), index=0)

        points = MEDAL_TO_POINTS.get(medal, 0)
        st.write(f"Points for {medal}: **{points}**")

        if st.button("Save Result", type="primary", use_container_width=True):
            exec_sql(
                "INSERT INTO results(athlete_id, competition_id, event, medal, points) VALUES(?,?,?,?,?)",
                (a_map[a_choice], c_map[c_choice], event.strip(), medal, points)
            )
            st.success("Result saved!")

    st.divider()
    st.subheader("All Results")
    q = """
      SELECT r.id, a.name as athlete, c.name as competition, c.date, r.event, r.medal, r.points
      FROM results r
      JOIN athletes a ON a.id = r.athlete_id
      JOIN competitions c ON c.id = r.competition_id
      ORDER BY c.date DESC, a.name
    """
    results_df = df(q)
    st.dataframe(results_df, use_container_width=True)

# ---------- Leaderboard ----------
with tabs[2]:
    st.subheader("Leaderboard")
    col1, col2, col3 = st.columns(3)
    with col1:
        start_date = st.date_input("From", value=date(date.today().year, 1, 1))
    with col2:
        end_date = st.date_input("To", value=date.today())
    with col3:
        filter_div = st.text_input("Filter by Division (optional)")
    sql = """
      SELECT a.name,
             COALESCE(SUM(r.points),0) as total_points,
             SUM(CASE WHEN r.medal='Gold' THEN 1 ELSE 0 END) as golds,
             SUM(CASE WHEN r.medal='Silver' THEN 1 ELSE 0 END) as silvers,
             SUM(CASE WHEN r.medal='Bronze' THEN 1 ELSE 0 END) as bronzes
      FROM athletes a
      LEFT JOIN results r ON r.athlete_id = a.id
      LEFT JOIN competitions c ON c.id = r.competition_id
      WHERE (c.date BETWEEN ? AND ? OR c.date IS NULL)
        AND (? = '' OR a.division LIKE '%' || ? || '%')
      GROUP BY a.name
      ORDER BY total_points DESC, golds DESC, silvers DESC, bronzes DESC, a.name ASC
    """
    lb = df(sql, (start_date.isoformat(), end_date.isoformat(), filter_div, filter_div))
    st.dataframe(lb, use_container_width=True)

    st.download_button("Download Leaderboard (CSV)", lb.to_csv(index=False).encode("utf-8"),
                       file_name="leaderboard.csv", mime="text/csv")

# ---------- Import/Export ----------
with tabs[3]:
    st.subheader("Export CSVs")
    a = df("SELECT * FROM athletes")
    c = df("SELECT * FROM competitions")
    r = df("SELECT * FROM results")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.download_button("Athletes.csv", a.to_csv(index=False).encode("utf-8"),
                           file_name="athletes.csv", mime="text/csv")
    with col2:
        st.download_button("Competitions.csv", c.to_csv(index=False).encode("utf-8"),
                           file_name="competitions.csv", mime="text/csv")
    with col3:
        st.download_button("Results.csv", r.to_csv(index=False).encode("utf-8"),
                           file_name="results.csv", mime="text/csv")

    st.divider()
    st.subheader("Bulk Import (optional)")
    st.caption("Upload CSVs with matching columns to add many records at once.")
    up_choice = st.selectbox("Import into table", ["athletes", "competitions", "results"])
    file = st.file_uploader("CSV file", type=["csv"])
    if file is not None:
        try:
            data = pd.read_csv(file)
            with get_conn() as conn:
                data.to_sql(up_choice, conn, if_exists="append", index=False)
            st.success(f"Imported {len(data)} rows into '{up_choice}'.")
        except Exception as e:
            st.error(f"Import failed: {e}")

# ---------- Footer ----------
st.caption("© Your Dojo – Medal Tracker")

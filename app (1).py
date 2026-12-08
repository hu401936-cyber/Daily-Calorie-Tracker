"""Simple calorie tracker for Pakistani meals (Streamlit + Groq)."""
import json
import os
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

# ---------------------------------------------------------------- settings
# If Groq retires this model, pick a current free one at console.groq.com/docs/models
GROQ_MODEL = "llama-3.3-70b-versatile"
MEALS = ["Breakfast", "Lunch", "Dinner", "Snacks"]
DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)

ACTIVITY = {
    "Sedentary (little or no exercise)": 1.2,
    "Lightly active (exercise 1-3 days/week)": 1.375,
    "Moderately active (exercise 3-5 days/week)": 1.55,
    "Very active (exercise 6-7 days/week)": 1.725,
    "Extra active (hard training or physical job)": 1.9,
}
# Daily calorie adjustment: 500 kcal/day is about 0.5 kg/week; 275 is about 0.25 kg/week
GOALS = {
    "Maintain weight": 0,
    "Gradual loss (about 0.5 kg per week)": -500,
    "Gradual gain (about 0.25 kg per week)": 275,
}
MIN_KCAL = {"Male": 1500, "Female": 1200}  # never plan below these

# name, portion, grams, kcal, protein g, carbs g, fat g  (approximate, per portion)
_FOODS = [
    ("Roti (atta)", "1 medium", 40, 120, 3.5, 22, 2),
    ("Phulka", "1 small", 30, 85, 2.8, 17, 0.5),
    ("Paratha (plain)", "1 medium", 80, 260, 5, 32, 12),
    ("Aloo paratha", "1 medium", 120, 300, 6, 40, 13),
    ("Naan", "1 piece", 90, 260, 8, 45, 5),
    ("Puri", "1 piece", 40, 150, 2.5, 17, 8),
    ("Rice (boiled)", "1 cup", 160, 200, 4, 44, 0.5),
    ("Chicken biryani", "1 plate", 300, 450, 20, 55, 16),
    ("Vegetable pulao", "1 plate", 250, 380, 9, 55, 13),
    ("Daal chana", "1 katori", 200, 230, 11, 30, 7),
    ("Daal masoor", "1 katori", 200, 180, 10, 24, 5),
    ("Daal mash", "1 katori", 200, 220, 11, 25, 9),
    ("Daal moong", "1 katori", 200, 170, 10, 23, 4),
    ("Chicken karahi", "1 serving", 200, 330, 28, 6, 22),
    ("Chicken salan (curry)", "1 katori", 200, 280, 24, 6, 17),
    ("Chicken qorma", "1 katori", 200, 330, 24, 8, 23),
    ("Mutton karahi", "1 serving", 200, 400, 26, 5, 31),
    ("Qeema (mince)", "1 katori", 200, 350, 25, 6, 25),
    ("Beef nihari", "1 katori", 250, 420, 28, 6, 31),
    ("Haleem", "1 katori", 250, 300, 17, 28, 13),
    ("Seekh kebab", "1 piece", 60, 150, 10, 3, 11),
    ("Chapli kebab", "1 piece", 100, 250, 15, 8, 17),
    ("Shami kebab", "1 piece", 50, 110, 7, 6, 6),
    ("Chicken tikka", "1 piece", 100, 170, 24, 2, 7),
    ("Fried fish", "1 piece", 120, 250, 22, 8, 14),
    ("Aloo gobi", "1 katori", 200, 200, 4, 22, 11),
    ("Aloo salan", "1 katori", 200, 220, 3, 28, 11),
    ("Bhindi (okra)", "1 katori", 200, 170, 4, 14, 11),
    ("Palak paneer", "1 katori", 200, 290, 12, 10, 22),
    ("Saag", "1 katori", 200, 220, 7, 10, 17),
    ("Chana masala", "1 katori", 200, 270, 11, 35, 10),
    ("Rajma", "1 katori", 200, 230, 11, 33, 6),
    ("Dahi (plain yogurt)", "1 katori", 100, 60, 3.5, 4.5, 3.2),
    ("Raita", "1 katori", 100, 55, 3, 5, 2.5),
    ("Lassi (sweet)", "1 glass", 250, 200, 6, 30, 6),
    ("Lassi (salty)", "1 glass", 250, 90, 6, 8, 4),
    ("Doodh (full-fat milk)", "1 glass", 240, 150, 8, 12, 8),
    ("Chai (milk and sugar)", "1 cup", 150, 70, 2, 10, 2.5),
    ("Chai (milk, no sugar)", "1 cup", 150, 40, 2, 3, 2),
    ("Egg (boiled)", "1 large", 50, 75, 6.5, 0.5, 5),
    ("Egg (fried)", "1 large", 46, 95, 6, 0.5, 7.5),
    ("Omelette (2 eggs)", "1 serving", 120, 210, 13, 2, 16),
    ("Samosa", "1 piece", 60, 150, 3, 17, 8),
    ("Pakora", "4 pieces", 80, 230, 5, 20, 14),
    ("Chana chaat", "1 plate", 150, 200, 8, 30, 5),
    ("Fruit chaat", "1 bowl", 200, 130, 1.5, 30, 0.5),
    ("Salad (cucumber, tomato, onion)", "1 plate", 100, 25, 1, 5, 0.2),
    ("Banana", "1 medium", 118, 105, 1.3, 27, 0.4),
    ("Apple", "1 medium", 180, 95, 0.5, 25, 0.3),
    ("Mango", "1 medium", 200, 130, 1.5, 32, 0.8),
    ("Suji halwa", "1 serving", 100, 300, 3, 40, 14),
    ("Kheer", "1 katori", 150, 250, 6, 38, 8),
    ("Gulab jamun", "1 piece", 50, 150, 2, 22, 6),
    ("Biscuit (plain tea biscuit)", "1 piece", 10, 45, 0.6, 7, 1.7),
    ("Cold drink", "1 can (330 ml)", 330, 140, 0, 35, 0),
]
FOODS = [
    dict(zip(["name", "portion", "grams", "kcal", "protein", "carbs", "fat"], f))
    for f in _FOODS
]

# ---------------------------------------------------------------- storage
def data_path(user):
    safe = re.sub(r"[^a-z0-9_-]", "", user.lower())
    return DATA_DIR / f"{safe or 'guest'}.json"


def load(user):
    p = data_path(user)
    if p.exists():
        try:
            return json.loads(p.read_text())
        except json.JSONDecodeError:
            pass
    return {"profile": None, "custom_foods": [], "log": []}


def save(data):
    data_path(st.session_state.user).write_text(json.dumps(data, indent=1))


# ---------------------------------------------------------------- calculations
def target_calc(p):
    """Return the calculation steps, or None if no target is allowed."""
    if p["age"] < 18 or p.get("preg"):
        return None
    sex_const = 5 if p["sex"] == "Male" else -161
    bmr = 10 * p["weight"] + 6.25 * p["height_cm"] - 5 * p["age"] + sex_const
    factor = ACTIVITY[p["activity"]]
    tdee = bmr * factor
    adjust = GOALS[p["goal"]]
    raw = tdee + adjust
    floor = MIN_KCAL[p["sex"]]
    return dict(sex_const=sex_const, bmr=bmr, factor=factor, tdee=tdee,
                adjust=adjust, raw=raw, floor=floor, target=round(max(raw, floor)))


def totals(entries):
    return {k: sum(e[k] * e["servings"] for e in entries)
            for k in ("kcal", "protein", "carbs", "fat")}


# ---------------------------------------------------------------- Groq (AI)
def ask_groq(system, prompt, json_mode=False):
    """Returns (text, error_message)."""
    try:
        key = st.secrets["GROQ_API_KEY"]
    except Exception:
        key = os.environ.get("GROQ_API_KEY")
    if not key:
        return None, "AI is not set up yet. Add GROQ_API_KEY in the app's Secrets."
    try:
        from groq import Groq
        extra = {"response_format": {"type": "json_object"}} if json_mode else {}
        r = Groq(api_key=key).chat.completions.create(
            model=GROQ_MODEL, temperature=0.3, **extra,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": prompt}])
        return r.choices[0].message.content, None
    except Exception as e:
        return None, f"AI is unavailable right now ({type(e).__name__}). Please try again later."


SYSTEM_EST = (
    "You estimate nutrition for one household portion of a food, usually Pakistani. "
    'Reply ONLY with JSON: {"grams":n,"kcal":n,"protein":n,"carbs":n,"fat":n}. '
    "Numbers only, typical home-cooked values."
)
SYSTEM_TIP = (
    "You are a kind food-tracking assistant for adults in Pakistan. Write at most 3 short "
    "sentences: one encouraging observation about today's intake and one practical, "
    "realistic tip using common Pakistani foods. Never shame or blame. Never use words like "
    "bad, cheat, guilty, junk or fat-shaming language. Do not give medical advice and never "
    "suggest eating less than the target."
)

# ---------------------------------------------------------------- UI pieces
st.set_page_config(page_title="Calorie Tracker", page_icon="🥗", layout="centered")
# Neutral CSS (no fixed colours) so it works in both light and dark mode.
st.markdown("""
<style>
.stButton > button, .stDownloadButton > button {
    min-height: 3.2rem; font-size: 1.1rem; border-radius: 12px; width: 100%;
}
.stTabs [data-baseweb="tab"] { font-size: 1.05rem; padding: 0.8rem 0.6rem; }
div[data-testid="stMetricValue"] { font-size: 2rem; }
</style>
""", unsafe_allow_html=True)


def today():
    return datetime.now(ZoneInfo("Asia/Karachi")).date()


def show_calc(p):
    calc = target_calc(p)
    if p["age"] < 18:
        st.warning("This app does not set calorie targets for people under 18. "
                   "Please talk to a doctor or a registered dietitian. You can still log foods.")
        return None
    if p.get("preg"):
        st.warning("Pregnancy and breastfeeding need personal advice. This app does not set a "
                   "calorie target. Please see a doctor or a registered dietitian. "
                   "You can still log foods.")
        return None
    st.subheader("How your daily target is calculated")
    st.markdown(
        f"**1. BMR (Mifflin-St Jeor)** = 10 × {p['weight']:g} kg + 6.25 × {p['height_cm']:.0f} cm "
        f"− 5 × {p['age']} {'+ 5' if p['sex'] == 'Male' else '− 161'} = **{calc['bmr']:.0f} kcal**\n\n"
        f"**2. Maintenance** = BMR × {calc['factor']} (activity) = **{calc['tdee']:.0f} kcal**\n\n"
        f"**3. Goal adjustment** = {calc['adjust']:+d} kcal → **{calc['raw']:.0f} kcal**\n\n"
        f"**4. Safety check:** never below {calc['floor']} kcal for {p['sex'].lower()}s."
    )
    if calc["raw"] < calc["floor"]:
        st.info(f"Your goal came out below the safe minimum, so your target is set to {calc['floor']} kcal.")
    st.success(f"Your daily target: **{calc['target']} kcal**")
    return calc


def profile_tab(data):
    p = data["profile"] or {}
    st.subheader("Your profile")
    age = st.number_input("Age (years)", 10, 100, int(p.get("age", 30)))
    sexes = ["Female", "Male"]
    sex = st.radio("Sex", sexes, index=sexes.index(p.get("sex", "Female")), horizontal=True)
    preg = False
    if sex == "Female":
        preg = st.checkbox("I am pregnant or breastfeeding", value=p.get("preg", False))
    unit = st.radio("Height unit", ["cm", "ft / in"], horizontal=True)
    h0 = float(p.get("height_cm", 165.0))
    if unit == "cm":
        height = st.number_input("Height (cm)", 100.0, 230.0, h0, 1.0)
    else:
        total_in = h0 / 2.54
        c1, c2 = st.columns(2)
        ft = c1.number_input("Feet", 3, 7, int(total_in // 12))
        inch = c2.number_input("Inches", 0.0, 12.0, round(total_in % 12, 1), 0.5)
        height = (ft * 12 + inch) * 2.54
    weight = st.number_input("Weight (kg)", 30.0, 250.0, float(p.get("weight", 70.0)), 0.5)
    acts, goals = list(ACTIVITY), list(GOALS)
    activity = st.selectbox("Activity level", acts, index=acts.index(p.get("activity", acts[0])))
    goal = st.selectbox("Goal", goals, index=goals.index(p.get("goal", goals[0])))

    if st.button("💾 Save profile", type="primary"):
        data["profile"] = dict(age=int(age), sex=sex, preg=preg, height_cm=float(height),
                               weight=float(weight), activity=activity, goal=goal)
        save(data)
        st.rerun()
    if data["profile"]:
        show_calc(data["profile"])

    st.divider()
    st.subheader("Backup and restore")
    st.caption("Download a backup now and then. On free hosting, saved files can be reset when the app restarts.")
    st.download_button("⬇️ Download my data", json.dumps(data, indent=1),
                       file_name=f"calorie-tracker-{st.session_state.user}.json")
    up = st.file_uploader("Restore from a backup file", type="json")
    if up and st.button("Restore this backup"):
        try:
            new = json.loads(up.read())
            assert {"profile", "custom_foods", "log"} <= set(new)
            save(new)
            st.rerun()
        except Exception:
            st.error("That file doesn't look like a backup from this app.")


def log_tab(data, day):
    st.subheader("Add food")
    foods = FOODS + [dict(f, custom=True) for f in data["custom_foods"]]
    idx = st.selectbox(
        "Food (type to search)", range(len(foods)),
        format_func=lambda i: f"{'⭐ ' if foods[i].get('custom') else ''}{foods[i]['name']} "
                              f"({foods[i]['portion']}) · {foods[i]['kcal']:.0f} kcal")
    meal = st.selectbox("Meal", MEALS)
    servings = st.number_input("Number of portions", 0.25, 20.0, 1.0, 0.25)
    if st.button("➕ Add to my log", type="primary"):
        f = foods[idx]
        data["log"].append(dict(id=uuid.uuid4().hex[:8], date=day.isoformat(), meal=meal,
                                name=f["name"], portion=f["portion"], servings=servings,
                                kcal=f["kcal"], protein=f["protein"], carbs=f["carbs"], fat=f["fat"]))
        save(data)
        st.rerun()

    st.divider()
    st.subheader(f"Log for {day.strftime('%A, %d %B')}")
    entries = [e for e in data["log"] if e["date"] == day.isoformat()]
    if not entries:
        st.caption("Nothing logged for this day yet.")
    for m in MEALS:
        items = [e for e in entries if e["meal"] == m]
        if not items:
            continue
        st.markdown(f"**{m}** · {totals(items)['kcal']:.0f} kcal")
        for e in items:
            label = f"{e['name']} × {e['servings']:g} ({e['portion']}) · {e['kcal'] * e['servings']:.0f} kcal"
            with st.expander(label):
                s = st.number_input("Portions", 0.25, 20.0, float(e["servings"]), 0.25, key=f"s{e['id']}")
                mm = st.selectbox("Meal", MEALS, index=MEALS.index(e["meal"]), key=f"m{e['id']}")
                c1, c2 = st.columns(2)
                if c1.button("Save changes", key=f"u{e['id']}"):
                    e["servings"], e["meal"] = s, mm
                    save(data)
                    st.rerun()
                if c2.button("🗑️ Delete", key=f"d{e['id']}"):
                    data["log"].remove(e)
                    save(data)
                    st.rerun()


def dashboard_tab(data, day):
    entries = [e for e in data["log"] if e["date"] == day.isoformat()]
    t = totals(entries)
    p = data["profile"]
    calc = target_calc(p) if p else None
    if not p:
        st.info("Set up your profile in the 👤 Profile tab to get a daily target.")

    c1, c2 = st.columns(2)
    c1.metric("Eaten", f"{t['kcal']:.0f} kcal")
    goals = None
    if calc:
        target = calc["target"]
        left = target - t["kcal"]
        if left >= 0:
            c2.metric("Remaining", f"{left:.0f} kcal")
        else:
            c2.metric("Above target by", f"{-left:.0f} kcal")
            st.info("That's okay. One day doesn't define your progress. Tomorrow is a fresh start. 💚")
        st.progress(min(1.0, t["kcal"] / target))
        # Simple guide split: 20% protein, 50% carbs, 30% fat of the target
        goals = {"protein": target * 0.20 / 4, "carbs": target * 0.50 / 4, "fat": target * 0.30 / 9}
    elif p:
        c2.metric("Target", "Not set")

    st.subheader("Macros")
    for key, label in [("protein", "Protein"), ("carbs", "Carbs"), ("fat", "Fat")]:
        if goals:
            st.write(f"**{label}:** {t[key]:.0f} g of about {goals[key]:.0f} g")
            st.progress(min(1.0, t[key] / goals[key]))
        else:
            st.write(f"**{label}:** {t[key]:.0f} g")

    st.subheader("Last 7 days")
    days = [day - timedelta(days=i) for i in range(6, -1, -1)]
    vals = [sum(e["kcal"] * e["servings"] for e in data["log"] if e["date"] == d.isoformat()) for d in days]
    st.bar_chart(pd.DataFrame({"Calories": vals}, index=pd.to_datetime(days)))
    logged = [v for v in vals if v > 0]
    if logged:
        avg = sum(logged) / len(logged)
        st.caption(f"Average on days you logged: {avg:.0f} kcal" + (f" (target {calc['target']})" if calc else ""))

    st.subheader("Friendly tip")
    if st.button("✨ Get a tip from AI"):
        if not entries:
            st.info("Log a meal first and I'll give you a tip.")
        else:
            names = ", ".join(f"{e['name']} x{e['servings']:g}" for e in entries)
            prompt = (f"Foods eaten today: {names}. Total {t['kcal']:.0f} kcal, protein {t['protein']:.0f} g, "
                      f"carbs {t['carbs']:.0f} g, fat {t['fat']:.0f} g. "
                      f"Daily target: {calc['target'] if calc else 'not set'} kcal.")
            text, err = ask_groq(SYSTEM_TIP, prompt)
            st.info(err or text)


def custom_tab(data):
    st.subheader("Add your own food")
    for k, v in dict(cf_name="", cf_portion="", cf_grams=0.0, cf_kcal=0.0,
                     cf_protein=0.0, cf_carbs=0.0, cf_fat=0.0).items():
        st.session_state.setdefault(k, v)

    def ai_fill():
        name, portion = st.session_state.cf_name.strip(), st.session_state.cf_portion.strip()
        if not name:
            st.session_state.cf_msg = "Type a food name first."
            return
        text, err = ask_groq(SYSTEM_EST, f"Food: {name}. Portion: {portion or 'one typical household serving'}.", True)
        if err:
            st.session_state.cf_msg = err
            return
        try:
            d = json.loads(text)
            for k in ("grams", "kcal", "protein", "carbs", "fat"):
                st.session_state[f"cf_{k}"] = max(0.0, float(d[k]))
            st.session_state.cf_msg = "AI estimate filled in. It is only a guess, so please check the numbers."
        except Exception:
            st.session_state.cf_msg = "Couldn't read the AI answer. Please type the values yourself."

    def add_food():
        s = st.session_state
        if not s.cf_name.strip() or s.cf_kcal <= 0 or s.cf_grams <= 0:
            s.cf_msg = "Please enter a name, grams and calories."
            return
        d = load(s.user)
        d["custom_foods"].append(dict(name=s.cf_name.strip(), portion=s.cf_portion.strip() or "1 portion",
                                      grams=s.cf_grams, kcal=s.cf_kcal, protein=s.cf_protein,
                                      carbs=s.cf_carbs, fat=s.cf_fat))
        save(d)
        for k in ("cf_name", "cf_portion"):
            s[k] = ""
        for k in ("grams", "kcal", "protein", "carbs", "fat"):
            s[f"cf_{k}"] = 0.0
        s.cf_msg = "Food saved! ⭐ You'll find it in the Log food tab."

    st.text_input("Food name", key="cf_name", placeholder="e.g. Aunty's kofta curry")
    st.text_input("Portion", key="cf_portion", placeholder="e.g. 1 katori")
    st.button("🤖 Estimate with AI", on_click=ai_fill)
    st.number_input("Grams per portion", min_value=0.0, step=10.0, key="cf_grams")
    st.number_input("Calories (kcal)", min_value=0.0, step=10.0, key="cf_kcal")
    c1, c2, c3 = st.columns(3)
    c1.number_input("Protein (g)", min_value=0.0, step=1.0, key="cf_protein")
    c2.number_input("Carbs (g)", min_value=0.0, step=1.0, key="cf_carbs")
    c3.number_input("Fat (g)", min_value=0.0, step=1.0, key="cf_fat")
    st.button("💾 Save food", type="primary", on_click=add_food)
    if st.session_state.get("cf_msg"):
        st.info(st.session_state.cf_msg)

    if data["custom_foods"]:
        st.divider()
        st.subheader("My foods")
        for i, f in enumerate(data["custom_foods"]):
            a, b = st.columns([4, 1])
            a.write(f"**{f['name']}** ({f['portion']}) · {f['kcal']:.0f} kcal")
            if b.button("🗑️", key=f"cd{i}"):
                data["custom_foods"].pop(i)
                save(data)
                st.rerun()


# ---------------------------------------------------------------- main
st.title("🥗 Calorie Tracker")
st.text_input("Your name (keeps your data separate)", value="guest", key="user")
data = load(st.session_state.user)
day = st.date_input("Date", value=today(), max_value=today())

tabs = st.tabs(["📊 Dashboard", "🍽️ Log food", "➕ My foods", "👤 Profile"])
with tabs[0]:
    dashboard_tab(data, day)
with tabs[1]:
    log_tab(data, day)
with tabs[2]:
    custom_tab(data)
with tabs[3]:
    profile_tab(data)

st.caption("Values are approximate and for general information only. "
           "This app is not medical advice. For health conditions, see a doctor or registered dietitian.")

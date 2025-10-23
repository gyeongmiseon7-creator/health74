import streamlit as st
import pandas as pd
import numpy as np
import datetime as dt
import math
import matplotlib.pyplot as plt
from pathlib import Path

st.set_page_config(page_title="건강 코칭 · 칼로리 트래커", page_icon="💪", layout="wide")

DATA_PATH = Path("data.csv")
FOOD_DB_PATH = Path("foods.csv")

# ------------------------
# 유틸 함수
# ------------------------
def load_food_db():
    if FOOD_DB_PATH.exists():
        try:
            df = pd.read_csv(FOOD_DB_PATH)
            df["name"] = df["name"].astype(str)
            df["unit"] = df["unit"].astype(str)
            df["kcal_per_unit"] = pd.to_numeric(df["kcal_per_unit"], errors="coerce").fillna(0.0)
            return df
        except Exception:
            pass
    # 기본 DB
    df = pd.DataFrame([
        {"name":"그릭요거트(플레인) 100g","unit":"1회(100g)","kcal_per_unit":100},
        {"name":"토마토 1개(150g)","unit":"1개","kcal_per_unit":30},
        {"name":"사과 1/2개(100g)","unit":"0.5개","kcal_per_unit":50},
        {"name":"달걀 1개","unit":"1개","kcal_per_unit":70},
        {"name":"고구마 1/2개(75g)","unit":"0.5개","kcal_per_unit":60},
        {"name":"쌀밥 1공기(200g)","unit":"1공기","kcal_per_unit":300},
        {"name":"한식반찬 1접시(작)","unit":"1접시","kcal_per_unit":200},
        {"name":"국 1그릇","unit":"1그릇","kcal_per_unit":80},
        {"name":"삼겹살 150g","unit":"150g","kcal_per_unit":450},
        {"name":"삼겹살 200g","unit":"200g","kcal_per_unit":600},
        {"name":"소주 1/4병(90ml)","unit":"0.25병","kcal_per_unit":160},
        {"name":"소주 1/2병(180ml)","unit":"0.5병","kcal_per_unit":320},
        {"name":"견과류 10g","unit":"10g","kcal_per_unit":60},
    ])
    df.to_csv(FOOD_DB_PATH, index=False)
    return df

def save_row(row):
    if DATA_PATH.exists():
        df = pd.read_csv(DATA_PATH)
        df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    else:
        df = pd.DataFrame([row])
    df.to_csv(DATA_PATH, index=False)

def load_data():
    if DATA_PATH.exists():
        return pd.read_csv(DATA_PATH, parse_dates=["date"])
    return pd.DataFrame(columns=["date","weight","intake_kcal","burn_kcal","net_kcal","target_kcal","score"])

def mifflin_st_jeor(sex, age, height_cm, weight_kg):
    # 여성: 10*kg + 6.25*cm - 5*age - 161
    # 남성: 10*kg + 6.25*cm - 5*age + 5
    if sex == "여성":
        return 10*weight_kg + 6.25*height_cm - 5*age - 161
    else:
        return 10*weight_kg + 6.25*height_cm - 5*age + 5

def tdee_from_factor(bmr, factor):
    return bmr * factor

def kcal_from_steps(steps, weight):
    # 보수적 추정: 0.045 kcal/step, 체중에 따라 약간 보정
    if steps is None:
        return 0.0
    return float(steps) * 0.045 * (weight/60.0)

def kcal_from_met(met, minutes, weight):
    # kcal = MET * 3.5 * 체중(kg) * 시간(h) / 200
    if minutes is None:
        return 0.0
    hours = float(minutes) / 60.0
    return met * 3.5 * weight * hours / 200.0

def score_from_delta(delta, bandwidth=200):
    # 목표 칼로리 대비 오차(Δkcal)에 따라 0~100 점수 환산
    # Δ가 0이면 100점, bandwidth(±200kcal) 이내면 선형 감소, 초과하면 0점
    d = abs(delta)
    if d >= bandwidth:
        return 0
    return int((1 - d / bandwidth) * 100)

def emoji_for_score(score):
    if score >= 85: return "🔵 훌륭해요!"
    if score >= 60: return "🟡 좋아요"
    return "🔴 주의"

# ------------------------
# 사이드바: 개인 정보 & 목표
# ------------------------
with st.sidebar:
    st.header("개인 정보 & 목표")
    sex = st.radio("성별", ["여성","남성"], index=0, horizontal=True)
    age = st.number_input("나이", min_value=18, max_value=100, value=52, step=1)
    height_cm = st.number_input("키(cm)", min_value=130, max_value=210, value=160, step=1)
    weight_kg = st.number_input("현재 체중(kg)", min_value=35.0, max_value=200.0, value=64.0, step=0.1, format="%.1f")
    target_weight = st.number_input("목표 체중(kg)", min_value=35.0, max_value=200.0, value=58.0, step=0.1, format="%.1f")
    start_date = st.date_input("프로그램 시작일", value=dt.date.today())
    end_date = st.date_input("목표 달성일", value=start_date + dt.timedelta(days=180))

    bmr = mifflin_st_jeor(sex, age, height_cm, weight_kg)
    st.caption(f"기초대사량(BMR) 추정: **{int(bmr)} kcal/일**")

    activity_factor = st.selectbox("활동 계수(평일 1만보/주말 2만보 기준)", [1.35, 1.45, 1.6], index=1, help="수치가 높을수록 활동량이 많음")
    tdee = tdee_from_factor(bmr, activity_factor)
    st.caption(f"일일 총소모(TDEE) 추정: **{int(tdee)} kcal/일**")

    # 목표 감량 속도 → 일일 적정 열량
    kg_to_lose = max(weight_kg - target_weight, 0.0)
    total_days = max((end_date - start_date).days, 1)
    daily_deficit = (kg_to_lose * 7700) / total_days  # kcal/day
    target_intake_kcal = max(tdee - daily_deficit, 1000)  # 안전장치
    st.markdown(f"**권장 섭취 열량(일일): {int(target_intake_kcal)} kcal**  \n(목표 감량 속도 기준, 일일 적정 적자: {int(daily_deficit)} kcal)")

st.title("💪 갱년기·당뇨 리스크 건강 코칭 (Streamlit)")
st.write("아래에 오늘의 식단과 운동을 입력하세요. 저장하면 좌측의 개인 정보 및 목표에 따라 자동으로 코칭과 그래프가 생성됩니다.")

# ------------------------
# 입력 섹션
# ------------------------
col1, col2 = st.columns(2)

food_db = load_food_db()

with col1:
    st.subheader("🍽️ 오늘의 식단 입력")
    date = st.date_input("기록 날짜", value=dt.date.today(), key="date_input_main")
    # 사전 정의 음식 선택
    selection = st.multiselect("음식 선택(여러 개 가능)", options=food_db["name"].tolist())
    qtys = {}
    total_intake = 0.0
    for item in selection:
        col_a, col_b = st.columns([3,1])
        with col_a:
            st.caption(item + " · " + food_db.loc[food_db["name"]==item, "unit"].values[0])
        with col_b:
            qty = st.number_input(f"개수", min_value=0.0, value=1.0, step=0.5, key=f"qty_{item}")
            qtys[item] = qty
        kcal_unit = float(food_db.loc[food_db["name"]==item, "kcal_per_unit"].values[0])
        total_intake += kcal_unit * qty

    st.markdown("---")
    st.markdown("**직접 추가 (자유 입력)**")
    custom_food = st.text_input("음식 이름", placeholder="예: 닭가슴살 100g")
    custom_kcal = st.number_input("해당 음식 칼로리(kcal)", min_value=0.0, step=10.0, value=0.0)
    custom_qty = st.number_input("개수/회수", min_value=0.0, step=0.5, value=0.0)
    if custom_food and custom_kcal and custom_qty:
        total_intake += custom_kcal * custom_qty

    st.info(f"🥗 **총 섭취 칼로리: {int(total_intake)} kcal**")

with col2:
    st.subheader("🏃 오늘의 운동 입력")
    steps = st.number_input("걷기(보)", min_value=0, step=500, value=10000)
    walk_min = st.number_input("빠르게 걷기(분)", min_value=0, step=10, value=0, help="선택 입력")
    trek_min = st.number_input("트레킹(분)", min_value=0, step=10, value=0)
    strength_min = st.number_input("근력운동(분)", min_value=0, step=5, value=10)

    # 운동 키로칼 계산
    kcal_steps = kcal_from_steps(steps, weight_kg)
    kcal_walk = kcal_from_met(3.8, walk_min, weight_kg)  # 빠르게 걷기 MET ~ 3.8
    kcal_trek = kcal_from_met(6.0, trek_min, weight_kg)  # 트레킹 MET ~ 6.0
    kcal_strength = kcal_from_met(4.0, strength_min, weight_kg)  # 가벼운 근력 MET ~ 4.0

    total_burn = kcal_steps + kcal_walk + kcal_trek + kcal_strength
    st.info(f"🔥 **총 소모 칼로리(추정): {int(total_burn)} kcal**")

st.markdown("---")

# 순칼로리 & 스코어
net_kcal = total_intake - total_burn
delta_from_target = total_intake - target_intake_kcal
score = score_from_delta(delta_from_target)
st.subheader("📈 오늘의 결과")
st.write(f"• 목표 대비 섭취 오차(Δ): **{int(delta_from_target)} kcal**  \n• 순칼로리(섭취-소모): **{int(net_kcal)} kcal**  \n• 일일 점수: **{score}/100** {emoji_for_score(score)}")

# 점수 바 시각화 (matplotlib, 단일 플롯, 색상 지정 안 함)
fig = plt.figure(figsize=(6,1.2))
plt.barh([0], [max(0, 100)], height=0.5)  # 바닥
plt.barh([0], [score], height=0.5)
plt.xlim(0, 100); plt.yticks([]); plt.xlabel("오늘의 달성도(0~100)")
st.pyplot(fig, use_container_width=False)

# 저장
if st.button("💾 오늘 기록 저장하기"):
    row = {
        "date": pd.to_datetime(date),
        "weight": weight_kg,
        "intake_kcal": round(total_intake, 1),
        "burn_kcal": round(total_burn, 1),
        "net_kcal": round(net_kcal, 1),
        "target_kcal": round(target_intake_kcal, 1),
        "score": int(score),
    }
    save_row(row)
    st.success("저장되었습니다! 좌측 메뉴에서 개인 정보/목표를 조정하면 권장 섭취/점수도 함께 업데이트됩니다.")

st.markdown("---")
st.subheader("📊 히스토리 & 그래프")

data = load_data()
if not data.empty:
    # 날짜 정렬
    data = data.sort_values("date")
    colg1, colg2 = st.columns(2)
    with colg1:
        st.write("일별 섭취 vs 목표")
        fig1 = plt.figure()
        plt.plot(data["date"], data["intake_kcal"], label="섭취")
        plt.plot(data["date"], data["target_kcal"], label="목표 섭취")
        plt.xlabel("날짜"); plt.ylabel("kcal")
        plt.legend()
        st.pyplot(fig1, use_container_width=True)
    with colg2:
        st.write("일별 순칼로리(섭취-소모)")
        fig2 = plt.figure()
        plt.plot(data["date"], data["net_kcal"], label="순칼로리")
        plt.axhline(0, linestyle="--")
        plt.xlabel("날짜"); plt.ylabel("kcal")
        plt.legend()
        st.pyplot(fig2, use_container_width=True)

    st.write("원시 데이터")
    st.dataframe(data, use_container_width=True)
else:
    st.info("아직 저장된 데이터가 없습니다. 오늘 기록을 저장해 보세요!")

st.markdown("---")
st.caption("※ 본 앱의 칼로리 및 권장량은 참고용이며, 개인의 건강 상태에 따라 다를 수 있습니다. 필요시 전문의와 상담하세요.")

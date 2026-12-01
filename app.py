# 파일: app.py
# 역할: Streamlit 기반 스피치 연습, 분석 결과 표시 및 기록 조회 메인 화면

import os
import re
import json
import datetime
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import tempfile
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import style
from pacer import pacemaker_html
import analysis
import db
import charts
from messages import score_message, speed_message, pause_message, target_gap_message, score_chip, speed_chip

# 앱 시작 시 DB 초기화
db.init_db()

# 모델 사전 워밍업
@st.cache_resource
def warm_up():
    analysis.load_models()
    return True


# ==========================================
# 레이아웃 및 스타일 구성 (U5-1 로고 및 타이틀)
# ==========================================
def to_local(created_at):
    """저장된 시각(UTC)을 사용자 브라우저 시간대의 '연-월-일 시:분'으로 바꿔요."""
    try:
        tz_name = getattr(st.context, "timezone", None) or "Asia/Seoul"
        dt = datetime.fromisoformat(created_at)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(ZoneInfo(tz_name)).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(created_at)
st.set_page_config(page_title="스피치로그 (SpeechLog)", page_icon="assets/speechlog_logo.png", layout="centered")
style.apply_style()

st.image("assets/speechlog_logo.png", width=110)
st.title("스피치로그 (SpeechLog)")
loading_box = st.empty()
with loading_box:
    style.callout("처음 접속 시 서버 준비로 10~20초 정도 소요될 수 있습니다. 잠시만 기다려 주세요.")
warm_up()
loading_box.empty()

# 탭 구성 (C8/U5-1 공통 알약 탭)
tab1, tab2 = st.tabs(
    ["🎙️ 연습", "📈 내 기록"],
    width="stretch",
    key="main_tabs"
)

# ==========================================
# TAB 1: 연습
# ==========================================
with tab1:
    # 📦 카드 1: 대본 (U5-2)
    with st.container(key="card_script"):
        st.subheader("연습 정보 입력")

        # C8: help 옵션 제거 반영
        user_case = st.text_input(
            "스피치 종류(연습 이름)",
            placeholder="예) 00회사 면접, 졸업발표"
        )

        script_options = {"직접 입력": ""}
        if os.path.exists("scripts.csv"):
            df_csv = None
            for enc in ["utf-8-sig", "utf-8", "cp949", "euc-kr"]:
                try:
                    df_csv = pd.read_csv("scripts.csv", encoding=enc)
                    break
                except Exception:
                    continue

            if df_csv is not None:
                cols = list(df_csv.columns)
                if len(cols) >= 3:
                    for _, r in df_csv.iterrows():
                        id_val = str(r[cols[0]]).strip()
                        title_val = str(r[cols[1]]).strip()
                        content_val = str(r[cols[2]]).strip()
                        display_label = f"{id_val}. {title_val}" if id_val.isdigit() else title_val
                        if content_val and content_val != "nan":
                            script_options[display_label] = content_val
                elif len(cols) == 2:
                    for _, r in df_csv.iterrows():
                        title_val = str(r[cols[0]]).strip()
                        content_val = str(r[cols[2]]).strip()
                        if title_val and content_val and title_val != "nan":
                            script_options[title_val] = content_val

        if len(script_options) == 1:
            script_options["면접 대본 1"] = "안녕하십니까. 데이터사이언스학과 캡스톤디자인 6조 발표자입니다. 오늘 스피치로그 서비스를 소개하겠습니다."
            script_options["발표 대본 2"] = "한국어 낭독의 적정 속도는 초당 5음절에서 7음절 사이입니다. 또박또박 정확하게 발음하는 것이 중요합니다."

        selected_option = st.selectbox("대본 선택", list(script_options.keys()))

        if selected_option == "직접 입력":
            script_text = st.text_area("대본 직접 입력", placeholder="분석할 한글 대본 내용을 입력해 주세요.")
            script_title = "자유 입력 대본"
        else:
            script_text = st.text_area("대본 내용", value=script_options[selected_option], height=100)
            script_title = selected_option

    # 📦 카드 2: 목표 시간 (U5-2)
    with st.container(key="card_target"):
        st.subheader("목표 시간 (선택)")
        # U5-2: 소수점 제거 step=1, int 타입
        target_time_s = st.number_input("목표 발표 시간 (초)", min_value=0, value=0, step=1)
        
        # 목표 시간을 정하면 바로 아래에 읽기 시간 안내를 알약 모양으로 보여줌
        if target_time_s > 0 and script_text.strip():
            n_syl = len(re.findall(r"[가-힣]", script_text))
            if n_syl:
                lo = int(n_syl / 7 + 0.5)
                hi = int(n_syl / 5 + 0.5)
                style.pill(f"💡 {n_syl}음절 · 목표 {target_time_s}초 · 보통 {lo}~{hi}초 정도 걸려요")

        # C9: 콜아웃 공간 확보를 위해 height=380 지정
        if target_time_s > 0 and script_text.strip():
            with st.expander("대본 리드 연습하기"):
                try:
                    components.html(pacemaker_html(script_text, target_time_s), height=380, scrolling=True)
                except ValueError as e:
                    st.warning(str(e))

    # 📦 카드 3: 녹음 (U5-2)
    with st.container(key="card_record"):
        st.subheader("녹음")
        input_type = st.radio("입력 방식 선택", ["🎤 직접 녹음하기", "📁 음성 파일 업로드하기"], horizontal=True)

        if input_type == "🎤 직접 녹음하기":
            audio_data = st.audio_input("마이크 버튼을 눌러 녹음을 진행해 주세요.")
        else:
            audio_data = st.file_uploader("음성 파일을 선택해 주세요 (wav, m4a, mp3)", type=["wav", "m4a", "mp3"])

    # 🚀 분석하기 버튼
    if st.button("🚀 분석하기", type="primary", use_container_width=True):
        if not user_case.strip():
            st.warning("⚠️ 스피치 종류를 입력해 주세요.")
            st.stop()
            
        if not script_text.strip() or len(re.findall(r"[가-힣]", script_text)) == 0:
            st.warning("⚠️ 한글 대본을 입력해 주세요.")
            st.stop()
            
        if audio_data is None:
            st.warning("⚠️ 녹음된 음성이나 선택된 파일이 없습니다.")
            st.stop()

        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp_file:
            tmp_file.write(audio_data.read())
            tmp_wav_path = tmp_file.name

        try:
            with st.spinner("음성 및 발음 분석 중입니다..."):
                result = analysis.analyze(tmp_wav_path, script_text)

            if "error" in result:
                st.error(f"⚠️ {result['error']}")
                st.stop()

            os.makedirs("recordings", exist_ok=True)
            timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
            saved_audio_name = f"{user_case}_{timestamp_str}.wav"
            saved_audio_path = os.path.join("recordings", saved_audio_name)
            
            with open(saved_audio_path, "wb") as f:
                f.write(audio_data.getvalue())

            try:
                db.save_attempt(user_case, script_title, result, saved_audio_path, target_sec=target_time_s)
            except TypeError:
                db.save_attempt(user_case, script_title, result, saved_audio_path)

            st.session_state["result"] = result
            st.session_state["user_case"] = user_case
            st.session_state["script_text"] = script_text
            st.session_state["target_time_s"] = target_time_s

            style.pill("✅ 분석 완료 및 기록 저장 성공!", "ok")

        finally:
            if os.path.exists(tmp_wav_path):
                os.remove(tmp_wav_path)

    # 분석 결과 출력 영역
    if "result" in st.session_state:
        res = st.session_state["result"]
        ucase = st.session_state.get("user_case", user_case)
        stext = st.session_state.get("script_text", script_text)
        ttime = st.session_state.get("target_time_s", target_time_s)

        st.divider()
        st.subheader(f"📊 {ucase} 의 분석 결과")

        col1, col2, col3 = st.columns(3)
        col1.metric("발음 점수", f"{res.get('score')}점")
        col2.metric("말하기 속도 (음절/초)", f"{res.get('syl_per_s')}")
        col3.metric("쉬는 구간", f"{res.get('pause_count')}회")
        style.chips(score_chip(res.get("score")), speed_chip(res.get("syl_per_s")))

        with st.container(key="card_messages"):
            st.write(score_message(res.get("score")))
            st.write(speed_message(res.get("syl_per_s")))
            st.write(pause_message(res.get("pause_count"), res.get("pause_total_s")))

        ref_path = "data/reference.json" if os.path.exists("data/reference.json") else "reference.json"
        if os.path.exists(ref_path):
            try:
                with open(ref_path, "r", encoding="utf-8") as ref_f:
                    ref = json.load(ref_f)

                my_score = res.get("score", 0)
                mean_score = ref.get("score_mean", 0)
                my_rate = res.get("syl_per_s", res.get("artic_rate", 0))

                with st.container(key="card_compare"):
                    st.subheader("👥 평균과 비교")
                    style.chips((f"내 점수 {my_score}점 · 평균 {mean_score:.0f}점", ""),
                                (f"내 속도 {my_rate:.1f} · 일반 5~7", ""))
                    st.caption("※ 팀 3명이 바르게 읽은 녹음 기준입니다. 목소리 크기는 마이크마다 달라 비교하지 않습니다.")
            except Exception:
                pass

        if ttime > 0:
            gap_msg = target_gap_message(res.get("duration_s", 0), ttime)
            if "초과" in gap_msg:
                style.pill(gap_msg, "warn")
            elif "단축" in gap_msg:
                style.pill(gap_msg, "")
            else:
                style.pill(gap_msg, "ok")

        rec = res.get("recognized", {})
        main_text = rec.get("kresnik", "") if isinstance(rec, dict) else ""
        with st.container(key="card_check"):
            st.subheader("📝 대본 발음점검", help="대본과 다르게 들린 글자를 빨간색으로 표시했어요. 이 부분을 다시 연습해 보세요.")
            highlighted_script = ""
            for char, is_bad in res.get('marked', []):
                if is_bad:
                    highlighted_script += f"<span style='color: red; font-weight: bold; text-decoration: underline;'>{char}</span>"
                else:
                    highlighted_script += f"<span style='color: black;'>{char}</span>"

            st.markdown(
                f"<div style='margin-top: -10px; margin-bottom: 4px; padding: 4px 0;'>{highlighted_script}</div>",
                unsafe_allow_html=True
            )
            if main_text:
                st.caption("이렇게 들렸어요\n\n" + main_text)

        with st.container(key="card_volume"):
            st.subheader("🔊 소리 크기 변화 그래프")
            try:
                st.altair_chart(
                    charts.volume_chart(res.get("db", []), res.get("pauses", [])), 
                    use_container_width=True
                )
            except Exception:
                st.line_chart(res.get("db", []))

        st.write("")
        if st.button("🔄 다시 연습"):
            st.session_state.pop("result", None)
            st.session_state.pop("user_case", None)
            st.session_state.pop("script_text", None)
            st.session_state.pop("target_time_s", None)
            st.rerun()

# ==========================================
# TAB 2: 내 기록
# ==========================================
with tab2:
    if "auth_user" not in st.session_state:
        st.session_state["auth_user"] = None

    if st.session_state["auth_user"] is None:
        with st.container(key="card_history_search"):
            st.subheader("내 기록 (회차별 스피치 분석)")
            style.callout(
                "🔒 <b>내 기록을 지키는 비밀번호(PIN)예요</b><br>"
                "• <b>처음이라면</b>: 연습 이름과 숫자 4자리를 정해 입력해 주세요. 그 번호로 내 기록이 만들어져요.<br>"
                "• <b>다시 오셨다면</b>: 같은 연습 이름과 번호를 입력하면 기록을 볼 수 있어요.<br>"
                "⚠️ 번호를 잊으면 찾을 수 없어요. 카드·주민번호 같은 중요한 번호는 쓰지 마세요!"
            )
            input_name = st.text_input("스피치 종류(연습 이름)", key="history_user_input").strip()
            input_pin = st.text_input("PIN 번호 (숫자 4자리)", type="password", max_chars=4, key="history_pin_input")

            if st.button("확인", key="history_login_btn"):
                if not input_name:
                    st.warning("스피치 종류(연습 이름)를 입력해 주세요.")
                elif len(input_pin) != 4 or not input_pin.isdigit():
                    st.warning("PIN 번호는 숫자 4자리로 입력해 주세요.")
                else:
                    with db._conn() as conn:
                        is_valid = db.check_or_register(conn, input_name, input_pin)
                    if is_valid:
                        st.session_state["auth_user"] = input_name
                        st.rerun()
                    else:
                        st.error("PIN 번호가 일치하지 않습니다.")
    else:
        if st.button("로그아웃", key="history_logout_btn"):
            st.session_state["auth_user"] = None
            st.rerun()
        
        scripts_list = db.list_scripts(st.session_state["auth_user"])
        
        if not scripts_list:
            st.warning("아직 연습 기록이 없어요")
        else:
            with st.container(key="card_history_select"):
                selected_script_item = st.selectbox(
                    "대본 선택",
                    scripts_list,
                    format_func=lambda item: item.get("text", str(item)) if isinstance(item, dict) else str(item)
                )
                
                if isinstance(selected_script_item, dict):
                    target_script_id = selected_script_item.get("script_id")
                else:
                    target_script_id = selected_script_item

                rows = db.get_attempts(st.session_state["auth_user"], target_script_id)
            
            if not rows:
                st.warning("아직 연습 기록이 없어요")
            else:
                df_attempts = pd.DataFrame(rows)
                if "round" not in df_attempts.columns:
                    df_attempts["round"] = range(1, len(df_attempts) + 1)

                last = rows[-1]
                prev = rows[-2] if len(rows) >= 2 else None
                last_score = last.get("score") or 0
                m1, m2, m3 = st.columns(3)
                m1.metric("최근 점수", f"{last_score:.1f}")
                m2.metric("연습 횟수", f"{len(rows)}회")
                if prev is None:
                    m3.metric("지난 회차 대비", "-")
                else:
                    m3.metric("지난 회차 대비", f"{last_score - (prev.get('score') or 0):+.1f}점")

                with st.container(key="card_trend"):
                    st.subheader("회차별 변화")
                    if len(rows) < 2:
                        style.callout("2번 이상 연습하면 변화가 보여요.")
                    else:
                        col_c1, col_c2 = st.columns(2)
                        with col_c1:
                            try:
                                st.altair_chart(charts.history_chart(df_attempts, x="round", y="score", y_title="발음 점수"),
                                                use_container_width=True)
                            except Exception:
                                st.line_chart(df_attempts.set_index("round")[["score"]])
                        with col_c2:
                            speed_col = "syl_per_s" if "syl_per_s" in df_attempts.columns else None
                            if speed_col:
                                try:
                                    st.altair_chart(charts.history_chart(df_attempts, x="round", y=speed_col, y_title="말하기 속도"),
                                                    use_container_width=True)
                                except Exception:
                                    st.line_chart(df_attempts.set_index("round")[[speed_col]])

                st.subheader("연습 기록")
                for r in reversed(rows):
                    with st.container(key=f"card_attempt_{r.get('round')}"):
                        created_at_str = to_local(r.get("created_at", ""))
                        st.markdown(f"**{r.get('round')}회차 ({created_at_str})**")
                        sc = r.get("score") or 0
                        sp = r.get("syl_per_s") or 0
                        style.chips((f"발음 {sc:.0f}점", score_chip(sc)[1]),
                                    (f"{sp:.1f}음절/초", speed_chip(sp)[1]),
                                    (f"쉬는 구간 {r.get('pause_count') or 0}회", ""))
                        audio_path_val = r.get("audio_path") or ""
                        if audio_path_val and os.path.exists(audio_path_val):
                            st.audio(audio_path_val)
                        else:
                            style.muted("⚠️ 녹음 파일을 찾을 수 없어요.")

import streamlit as st
import pandas as pd
import requests
import base64
import cv2
import numpy as np

from io import StringIO
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlparse, parse_qs

st.set_page_config(page_title="Blood Test Station", page_icon="🩸", layout="centered")

GITHUB_TOKEN = st.secrets["GITHUB_TOKEN"]
GITHUB_REPO = st.secrets["GITHUB_REPO"]          # PythonianSt/PE2026
GITHUB_BRANCH = st.secrets.get("GITHUB_BRANCH", "main")
GITHUB_FILE = st.secrets.get("GITHUB_FILE", "student_registry_log.csv")


def bkk_now():
    return datetime.now(ZoneInfo("Asia/Bangkok")).strftime("%Y-%m-%d %H:%M:%S")


def read_qr_from_image(uploaded_img):
    file_bytes = np.asarray(bytearray(uploaded_img.getvalue()), dtype=np.uint8)
    img = cv2.imdecode(file_bytes, cv2.IMREAD_COLOR)
    detector = cv2.QRCodeDetector()
    data, _, _ = detector.detectAndDecode(img)
    return data.strip() if data else ""


def extract_student_id(qr_text):
    if not qr_text:
        return ""

    if "student_ID=" in qr_text:
        parsed = urlparse(qr_text)
        qs = parse_qs(parsed.query)
        return qs.get("student_ID", [""])[0]

    return qr_text.strip()


def rbs_color(rbs):
    try:
        rbs = float(rbs)
    except Exception:
        return "gray"

    # Random blood sugar mg/dL, simple screening rule
    if rbs < 70:
        return "red"
    if rbs < 140:
        return "green"
    if rbs < 200:
        return "yellow"
    return "red"


def color_label(color):
    return {
        "green": "🟢 ปกติ/ยอมรับได้",
        "yellow": "🟡 ควรทวนซ้ำ/เฝ้าระวัง",
        "red": "🔴 ควรแจ้งแพทย์/พยาบาล",
        "gray": "⚪ ยังประเมินไม่ได้",
    }.get(color, "⚪ ยังประเมินไม่ได้")


def github_get_file():
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{GITHUB_FILE}"
    headers = {"Authorization": f"token {GITHUB_TOKEN}"}
    params = {"ref": GITHUB_BRANCH}

    r = requests.get(url, headers=headers, params=params)

    if r.status_code == 404:
        return None, None

    r.raise_for_status()
    data = r.json()
    content = base64.b64decode(data["content"]).decode("utf-8-sig")
    return content, data["sha"]


def github_save_csv(df):
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{GITHUB_FILE}"
    headers = {"Authorization": f"token {GITHUB_TOKEN}"}

    _, sha = github_get_file()

    csv_text = df.to_csv(index=False, encoding="utf-8-sig")
    encoded = base64.b64encode(csv_text.encode("utf-8-sig")).decode("utf-8")

    payload = {
        "message": f"Append BloodTest data {bkk_now()}",
        "content": encoded,
        "branch": GITHUB_BRANCH,
    }

    if sha:
        payload["sha"] = sha

    r = requests.put(url, headers=headers, json=payload)
    r.raise_for_status()


def append_to_github(row):
    old_content, _ = github_get_file()
    new_row_df = pd.DataFrame([row])

    if old_content:
        old_df = pd.read_csv(StringIO(old_content), dtype=str).fillna("")

        all_cols = list(dict.fromkeys(list(old_df.columns) + list(new_row_df.columns)))

        old_df = old_df.reindex(columns=all_cols, fill_value="")
        new_row_df = new_row_df.reindex(columns=all_cols, fill_value="")

        new_df = pd.concat([old_df, new_row_df], ignore_index=True)
    else:
        new_df = new_row_df

    github_save_csv(new_df)


# ---------------- UI ----------------

st.title("🩸 Blood Test Station")
st.caption("สำหรับเจ้าหน้าที่ประจำสถานีเท่านั้น")

if "student_ID" not in st.session_state:
    st.session_state["student_ID"] = ""

st.subheader("1) Scan QR Code นักศึกษา")

qr_img = st.camera_input(
    "เปิดกล้องมือถือเพื่อถ่าย QR Code ของนักศึกษา",
    key="qr_camera"
)

if qr_img:
    qr_text = read_qr_from_image(qr_img)

    if qr_text:
        student_id_from_qr = extract_student_id(qr_text)
        st.session_state["student_ID"] = student_id_from_qr
        st.success(f"อ่าน QR สำเร็จ: {student_id_from_qr}")
    else:
        st.error("ยังอ่าน QR ไม่ได้ กรุณาถ่ายใหม่ให้ QR ชัดและอยู่กลางภาพ")

st.subheader("หรือกรอก student_ID แทน")

manual_student_id = st.text_input(
    "กรอก student_ID หาก scan QR ไม่ได้",
    value=st.session_state["student_ID"]
)

if manual_student_id:
    st.session_state["student_ID"] = manual_student_id.strip()

if not st.session_state["student_ID"]:
    st.warning("กรุณา scan QR หรือกรอก student_ID ก่อน")
    st.stop()

student_id = st.session_state["student_ID"]

st.info(f"เลขประจำตัวนักศึกษา: {student_id}")

st.subheader("2) Checklist และผลตรวจ")

rbs_checked = st.checkbox("ตรวจ Random Blood Sugar แล้ว")
rbs = st.number_input(
    "ผล Random Blood Sugar mg/dL",
    min_value=0.0,
    max_value=600.0,
    step=1.0
)

rbs_status = rbs_color(rbs)
st.markdown(f"### RBS: {rbs:.0f} mg/dL — {color_label(rbs_status)}")

hct = st.number_input(
    "Hematocrit (Hct) %",
    min_value=0.0,
    max_value=80.0,
    step=0.1
)

waist = st.number_input(
    "Waist Circumference (cm)",
    min_value=0.0,
    max_value=250.0,
    step=0.1
)

tube_done = st.checkbox("ใส่เลือดใน heparinized capillary tube หลอดแล้ว")

all_tubes_ok = tube_done
tube_status = "complete" if tube_done else "incomplete"

if tube_done:
    st.success("ยืนยันการเก็บเลือดใน heparinized capillary tube แล้ว")
else:
    st.warning("กรุณายืนยันการเก็บเลือดใน heparinized capillary tube")

st.subheader("3) ยืนยันก่อนบันทึก")

summary = {
    "student_ID": student_id,
    "timestamp_BKK": bkk_now(),
    "station": "BloodTest",
    "user_type": "staff",
    "RBS": round(rbs, 0),
    "RBS_status": rbs_status,
    "RBS_checked": rbs_checked,
    "Hct_percent": round(hct,1),
    "Waist_circumference_cm": round(waist,1),
    "capillary_tube_done": tube_done,
    "capillary_tube_status": tube_status,
}

st.dataframe(pd.DataFrame([summary]))

final_ok = st.checkbox("ยืนยันว่าข้อมูลถูกต้องและพร้อมบันทึก")

if st.button("Save ลง GitHub CSV"):

    if not rbs_checked:
        st.error("กรุณาติ๊กว่าได้ตรวจ Random Blood Sugar แล้ว")
        st.stop()

    if rbs <= 0:
        st.error("กรุณากรอกผล Random Blood Sugar")
        st.stop()

    if not all_tubes_ok:
        st.error("กรุณาติ๊กให้ครบว่าเก็บ capillary tubes ครบ 3 หลอด")
        st.stop()

    if not final_ok:
        st.error("กรุณาติ๊กยืนยันก่อนบันทึก")
        st.stop()

    try:
        append_to_github(summary)
        st.success("บันทึกผล Blood Test ลง GitHub CSV พร้อม timestamp_BKK แล้ว")
        st.info("หากทำซ้ำ ระบบจะ append เป็นแถวใหม่ตาม student_ID เดิม")
    except Exception as e:
        st.error(f"บันทึก GitHub ไม่สำเร็จ: {e}")

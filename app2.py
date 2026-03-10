# -*- coding: utf-8 -*-
"""
Created on Tue Mar 10 16:27:53 2026

@author: e010
"""
# -*- coding: utf-8 -*-
# -*- coding: utf-8 -*-
# -*- coding: utf-8 -*-
import streamlit as st
import gspread
import pandas as pd
import random
from google.oauth2.service_account import Credentials
import cloudinary
import cloudinary.uploader

# ==========================================
# 0. Cloudinary 連線設定
# ==========================================
cloudinary.config(
    cloud_name = st.secrets["cloudinary"]["cloud_name"],
    api_key = st.secrets["cloudinary"]["api_key"],
    api_secret = st.secrets["cloudinary"]["api_secret"],
    secure = True
)

# ==========================================
# 1. 連線到 Google 試算表
# ==========================================
@st.cache_resource
def init_google_services():
    creds_dict = st.secrets["gcp_service_account"]
    scopes = [
        'https://www.googleapis.com/auth/spreadsheets',
        'https://www.googleapis.com/auth/drive'
    ]
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    gc = gspread.authorize(creds)
    sheet = gc.open("GradingSystem").sheet1
    return sheet

sheet = init_google_services()

# ==========================================
# 2. 資料庫與 Cloudinary 操作函式 (✨ 姓名擴充版)
# ==========================================
def get_all_records():
    """取得所有資料並轉為 DataFrame (擴充為 7 欄)"""
    data = sheet.get_all_values()
    if len(data) <= 1:
        return pd.DataFrame()
        
    # 強制指定 7 個欄位
    columns = ['學號', '姓名', '簽到狀態', '作業狀態', '抽籤分數', '總分', '作品連結']
    
    cleaned_data = []
    for row in data[1:]: 
        # 補齊空欄位至 7 欄，避免該列長度不夠報錯
        row = row + [""] * (7 - len(row))
        cleaned_data.append(row[:7])
        
    df = pd.DataFrame(cleaned_data, columns=columns)
    
    # 強制轉為數字，確保後台顯示不會錯亂
    df['簽到狀態'] = pd.to_numeric(df['簽到狀態'], errors='coerce').fillna(0)
    df['作業狀態'] = pd.to_numeric(df['作業狀態'], errors='coerce').fillna(0)
    df['抽籤分數'] = pd.to_numeric(df['抽籤分數'], errors='coerce').fillna(-1)
    
    return df

def get_student_info(student_id):
    """純粹讀取學生資料，不做新增"""
    records = sheet.get_all_values()
    
    for i, row in enumerate(records):
        if i == 0: continue # 略過標題
        
        if len(row) > 0 and str(row[0]).strip() == str(student_id).strip():
            row_index = i + 1  
            # B欄(1)=姓名, C欄(2)=簽到, D欄(3)=作業, E欄(4)=抽籤
            name = row[1] if len(row) > 1 else "未知"
            attended = row[2] if len(row) > 2 else 0
            submitted = row[3] if len(row) > 3 else 0
            random_score = row[4] if len(row) > 4 else -1
            
            return row_index, name, attended, submitted, random_score
            
    return None # 找不到該學號

def create_new_student(student_id, student_name):
    """建立新的學生紀錄"""
    records = sheet.get_all_values()
    row_num = len(records) + 1
    if row_num == 1: 
        row_num = 2 # 保留第一列給標題
        
    # 新公式：C=簽到, D=作業, E=抽籤
    formula = f"=C{row_num}*70 + D{row_num}*20 + IF(E{row_num}>=0, E{row_num}, 0)"
    
    # 加入姓名，共 7 個欄位
    new_row = [str(student_id), str(student_name), 0, 0, -1, formula, "尚未繳交"]
    sheet.append_row(new_row, value_input_option='USER_ENTERED')
    
    actual_row = len(sheet.get_all_values())
    return actual_row, student_name, 0, 0, -1

def update_student_record(row_index, col_name, value):
    # 欄位向右移：C欄(3)=簽到, D欄(4)=作業, E欄(5)=抽籤, G欄(7)=連結
    col_map = {'attended': 3, 'submitted': 4, 'random_score': 5, 'file_link': 7}
    col_index = col_map[col_name]
    sheet.update_cell(row_index, col_index, value)

def upload_to_cloudinary(uploaded_file, student_id):
    response = cloudinary.uploader.upload(
        uploaded_file, 
        resource_type="auto",
        public_id=f"assignments/{student_id}_{uploaded_file.name}"
    )
    return response['secure_url']

# ==========================================
# 3. 網頁介面與邏輯 (Streamlit UI)
# ==========================================
st.set_page_config(page_title="雲端闖關評分系統", page_icon="☁️", layout="centered")

if 'teacher_logged_in' not in st.session_state:
    st.session_state.teacher_logged_in = False

tab_student, tab_teacher = st.tabs(["🧑‍🎓 學生闖關區", "👨‍🏫 老師後台總覽"])

# ------------------------------------------
# 🧑‍🎓 學生闖關區塊
# ------------------------------------------
with tab_student:
    st.title("☁️ 雲端闖關評分系統")
    student_id = st.text_input("👉 請輸入您的學號來開始：", placeholder="例如：1120001")
    
    if student_id:
        with st.spinner('連線至雲端資料庫中...'):
            student_info = get_student_info(student_id)
            
        # ✨ 首次登入的註冊機制
        if student_info is None:
            st.warning(f"🔍 查無學號 {student_id} 的資料。如果您是第一次登入，請建立您的檔案：")
            student_name = st.text_input("📝 請輸入您的真實姓名：", placeholder="例如：王小明")
            
            if st.button("✅ 註冊並開始闖關"):
                if student_name.strip() == "":
                    st.error("姓名不能為空喔！")
                else:
                    with st.spinner('為您建立專屬進度中...'):
                        create_new_student(student_id, student_name)
                    st.success("建立成功！畫面即將重整...")
                    st.rerun()
            else:
                st.stop() # 停止往下顯示，直到學生完成註冊
        else:
            # 已經有資料，解開包裹
            row_index, name, attended, submitted, random_score = student_info
            
        is_attended = (str(attended).strip() == '1')
        is_submitted = (str(submitted).strip() == '1')
        
        try:
            current_random_score = int(random_score)
        except ValueError:
            current_random_score = -1
        
        total_score = 0
        if is_attended: total_score += 70
        if is_submitted: total_score += 20
        if current_random_score >= 0: total_score += current_random_score
        
        st.divider()
        st.info(f"👤 目前登入身分： **學號 {student_id} － {name} 同學**")
        st.metric(label=f"🏆 您的目前總分", value=f"{total_score} 分", delta=f"滿分 100 分", delta_color="off")
        st.divider()
        
        # 📍 任務一：出席簽到
        st.subheader("📍 任務一：課程簽到 (70分)")
        if not is_attended:
            if st.button("🙋‍♂️ 點我進行今日簽到", key="btn_attend"):
                update_student_record(row_index, 'attended', 1)
                st.success("簽到成功！為確保分數更新，畫面即將重整。")
                st.rerun()
        else:
            st.success("✅ 已完成簽到！成功獲得 70 分。")
            
        st.divider()
        
        # 📂 任務二：作品繳交 
        st.subheader("📂 任務二：作品繳交 (20分)")
        if not is_submitted:
            uploaded_file = st.file_uploader("請上傳您的作品檔案", type=['pdf', 'png', 'jpg', 'zip', 'txt'])
            if uploaded_file is not None:
                if st.button("📤 確認繳交", key="btn_submit"):
                    with st.spinner("檔案飛向雲端中，請稍候... 🚀"):
                        cloud_link = upload_to_cloudinary(uploaded_file, student_id)
                        update_student_record(row_index, 'submitted', 1)
                        update_student_record(row_index, 'file_link', cloud_link)
                    st.success("作業繳交成功！")
                    st.rerun()
        else:
            st.success("✅ 作品已成功繳交！成功獲得 20 分。")
            
        st.divider()
        
        # 🎲 任務三：隨機抽籤
        st.subheader("🎲 任務三：命運抽籤 (最高 10 分)")
        if is_attended and is_submitted:
            if current_random_score == -1:
                st.warning("🔓 恭喜解鎖隱藏任務！試試手氣吧！")
                if st.button("🎰 抽取幸運分數", key="btn_random"):
                    luck_score = random.randint(0, 10)
                    update_student_record(row_index, 'random_score', luck_score)
                    st.success("抽籤完成！")
                    st.rerun()
            else:
                st.success(f"🎉 抽籤完成！你幸運地抽中了 **{current_random_score}** 分！")
        else:
            st.error("🔒 **鎖定中**：請先完成上方的「簽到」與「作品繳交」來解鎖此區域。")

# ------------------------------------------
# 👨‍🏫 老師後台區塊
# ------------------------------------------
with tab_teacher:
    st.title("👨‍🏫 班級成績總覽 (雲端同步)")
    
    if not st.session_state.teacher_logged_in:
        st.info("🔒 請輸入教師帳號與密碼以解鎖後台資料")
        username = st.text_input("教師帳號", key="login_username")
        password = st.text_input("教師密碼", type="password", key="login_password")
        
        if st.button("🔓 登入後台"):
            # 老師專屬的帳號密碼檢核
            if username == "hmchen18" and password == "hm8888":
                st.session_state.teacher_logged_in = True
                st.success("🔓 登入成功！歡迎主任，正在載入成績資料...")
                st.rerun()
            else:
                st.error("❌ 帳號或密碼錯誤，請重新輸入。")
                
    else:
        col1, col2 = st.columns([8, 2])
        with col1:
            if st.button("🔄 重新整理最新成績"):
                st.rerun()
        with col2:
            if st.button("🚪 登出後台"):
                st.session_state.teacher_logged_in = False
                st.rerun()
                
        df_students = get_all_records()
        
        if not df_students.empty:
            df_display = df_students.copy()
            # 確保學號前面有字串，方便觀看
            df_display['學號'] = df_display['學號'].apply(lambda x: f"{x}")
            
            # 美化狀態顯示
            df_display['簽到狀態'] = df_display['簽到狀態'].map({1: '✅ 已簽到', 0: '❌ 未簽到'})
            df_display['作業狀態'] = df_display['作業狀態'].map({1: '✅ 已繳交', 0: '❌ 未繳交'})
            df_display['抽籤分數'] = df_display['抽籤分數'].apply(lambda x: f"{int(x)} 分" if pd.notnull(x) and x >= 0 else "尚未抽籤")
            
            st.dataframe(
                df_display, 
                use_container_width=True,
                column_config={
                    "作品連結": st.column_config.LinkColumn("點擊查看作品")
                }
            )
            st.caption("☝️ 此表格已與 Google 試算表即時同步。點擊「作品連結」可開啟學生檔案。")
        else:
            st.info("目前試算表中還沒有任何學生紀錄。")
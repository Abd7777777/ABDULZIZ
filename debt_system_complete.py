import streamlit as st
import sqlite3
import hashlib
import pandas as pd
import plotly.express as px
from datetime import datetime, timedelta
import os
import json

# =============================================
# 🔧 إعدادات التطبيق الأساسية
# =============================================

st.set_page_config(
    page_title="نظام إدارة الديون المتكامل",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded"
)

# تحسينات للجوال
st.markdown("""
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#2E86AB">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<style>
    .main-header {
        font-size: 2.5rem;
        color: #2E86AB;
        text-align: center;
        margin-bottom: 1rem;
        font-weight: bold;
    }
    @media (max-width: 768px) {
        .main > div {
            padding: 0.5rem;
        }
        .stButton > button {
            width: 100%;
            font-size: 16px;
            padding: 12px;
        }
        .stTextInput > div > div > input {
            font-size: 16px;
        }
        .stSelectbox > div > div > select {
            font-size: 16px;
        }
        .stNumberInput > div > div > input {
            font-size: 16px;
        }
        .main-header {
            font-size: 2rem;
        }
    }
    .stat-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        padding: 1rem;
        border-radius: 10px;
        margin-bottom: 1rem;
        text-align: center;
    }
    .sidebar .sidebar-content {
        background: linear-gradient(180deg, #4facfe 0%, #00f2fe 100%);
    }
</style>
""", unsafe_allow_html=True)

# =============================================
# 🗃️ نظام قاعدة البيانات
# =============================================

class Database:
    def __init__(self):
        # على Heroku نستخدم SQLite في الذاكرة
        self.conn = sqlite3.connect(':memory:', check_same_thread=False)
        self.create_tables()
        self.create_default_data()
    
    def create_tables(self):
        cursor = self.conn.cursor()
        
        # جدول المستخدمين
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                full_name TEXT NOT NULL,
                phone TEXT,
                email TEXT,
                is_active INTEGER DEFAULT 1,
                created_at TEXT NOT NULL,
                last_login TEXT
            )
        ''')
        
        # جدول المستخدمين المعلقين
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS pending_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                full_name TEXT NOT NULL,
                phone TEXT,
                email TEXT,
                created_at TEXT NOT NULL,
                status TEXT DEFAULT 'pending'
            )
        ''')
        
        # جدول العملاء
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT,
                email TEXT,
                address TEXT,
                user_id INTEGER NOT NULL,
                notes TEXT,
                created_at TEXT NOT NULL
            )
        ''')
        
        # جدول الديون
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS debts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                debt_type TEXT NOT NULL,
                date TEXT NOT NULL,
                due_date TEXT,
                status TEXT DEFAULT 'unpaid',
                user_id INTEGER NOT NULL,
                description TEXT,
                created_at TEXT NOT NULL
            )
        ''')
        
        # جدول سجل العمليات
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS activity_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                table_name TEXT NOT NULL,
                record_id INTEGER,
                details TEXT,
                created_at TEXT NOT NULL
            )
        ''')
        
        self.conn.commit()
    
    def create_default_data(self):
        cursor = self.conn.cursor()
        
        # إضافة المدير الافتراضي
        default_password = hashlib.sha256("admin123".encode()).hexdigest()
        cursor.execute('''
            INSERT OR IGNORE INTO users 
            (username, password, role, full_name, created_at) 
            VALUES (?, ?, ?, ?, ?)
        ''', ('admin', default_password, 'admin', 'المدير الرئيسي', datetime.now().isoformat()))
        
        # إضافة مستخدم تجريبي
        cursor.execute('''
            INSERT OR IGNORE INTO users 
            (username, password, role, full_name, created_at) 
            VALUES (?, ?, ?, ?, ?)
        ''', ('user1', default_password, 'user', 'مستخدم تجريبي', datetime.now().isoformat()))
        
        self.conn.commit()
    
    def hash_password(self, password):
        return hashlib.sha256(password.encode()).hexdigest()

# =============================================
# 🔐 نظام المصادقة
# =============================================

class AuthSystem:
    def __init__(self, db):
        self.db = db
        self.current_user = None
    
    def login(self, username, password):
        cursor = self.db.conn.cursor()
        hashed_password = self.db.hash_password(password)
        
        cursor.execute('''
            SELECT * FROM users 
            WHERE username = ? AND password = ? AND is_active = 1
        ''', (username, hashed_password))
        
        user = cursor.fetchone()
        if user:
            self.current_user = user
            self.update_last_login(user[0])
            self.log_activity(user[0], "LOGIN", "users", user[0], "تسجيل دخول ناجح")
            return user
        return None
    
    def update_last_login(self, user_id):
        cursor = self.db.conn.cursor()
        cursor.execute('UPDATE users SET last_login = ? WHERE id = ?', 
                      (datetime.now().isoformat(), user_id))
        self.db.conn.commit()
    
    def log_activity(self, user_id, action, table_name, record_id, details):
        cursor = self.db.conn.cursor()
        cursor.execute('''
            INSERT INTO activity_log (user_id, action, table_name, record_id, details, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (user_id, action, table_name, record_id, details, datetime.now().isoformat()))
        self.db.conn.commit()

# =============================================
# 🏠 صفحة تسجيل الدخول
# =============================================

def login_page():
    st.markdown('<h1 class="main-header">🏦 نظام إدارة الديون المتكامل</h1>', unsafe_allow_html=True)
    
    col1, col2, col3 = st.columns([1, 2, 1])
    
    with col2:
        with st.form("login_form"):
            st.subheader("تسجيل الدخول")
            username = st.text_input("اسم المستخدم")
            password = st.text_input("كلمة المرور", type="password")
            submit = st.form_submit_button("🚀 دخول")
            
            if submit:
                user = st.session_state.auth.login(username, password)
                if user:
                    st.session_state.user = user
                    st.success(f"🎉 مرحباً {user[4]}!")
                    st.rerun()
                else:
                    st.error("❌ اسم المستخدم أو كلمة المرور غير صحيحة!")
        
        with st.expander("📝 إنشاء حساب جديد", expanded=False):
            with st.form("register_form"):
                st.subheader("إنشاء حساب جديد")
                new_username = st.text_input("اسم المستخدم الجديد")
                new_password = st.text_input("كلمة المرور الجديدة", type="password")
                confirm_password = st.text_input("تأكيد كلمة المرور", type="password")
                full_name = st.text_input("الاسم الكامل")
                phone = st.text_input("رقم الهاتف")
                email = st.text_input("البريد الإلكتروني")
                
                if st.form_submit_button("إنشاء الحساب"):
                    if new_password != confirm_password:
                        st.error("❌ كلمات المرور غير متطابقة!")
                    elif not all([new_username, new_password, full_name]):
                        st.error("❌ الرجاء ملء جميع الحقول المطلوبة!")
                    else:
                        register_new_user(new_username, new_password, full_name, phone, email)

def register_new_user(username, password, full_name, phone, email):
    cursor = st.session_state.db.conn.cursor()
    
    try:
        # التحقق من عدم وجود اسم مستخدم مكرر
        cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
        if cursor.fetchone():
            st.error("❌ اسم المستخدم موجود مسبقاً!")
            return
        
        cursor.execute("SELECT id FROM pending_users WHERE username = ?", (username,))
        if cursor.fetchone():
            st.error("❌ هناك طلب قيد المراجعة لهذا المستخدم!")
            return
        
        # تسجيل المستخدم الجديد في انتظار الموافقة
        hashed_password = st.session_state.db.hash_password(password)
        cursor.execute('''
            INSERT INTO pending_users 
            (username, password, full_name, phone, email, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (username, hashed_password, full_name, phone, email, datetime.now().isoformat()))
        
        st.session_state.db.conn.commit()
        st.success("✅ تم إنشاء طلب التسجيل بنجاح! يرجى انتظار موافقة المدير.")
        
    except Exception as e:
        st.error(f"❌ خطأ في إنشاء الحساب: {e}")

# =============================================
# 📊 لوحة التحكم
# =============================================

def dashboard(user_id, is_admin=False):
    if is_admin:
        admin_dashboard(user_id)
    else:
        user_dashboard(user_id)

def admin_dashboard(user_id):
    st.sidebar.title(f"👑 {st.session_state.user[4]}")
    st.sidebar.success("وضع المدير")
    
    menu_options = [
        "📊 لوحة التحكم", 
        "👥 إدارة المستخدمين", 
        "💼 إدارة العملاء", 
        "💰 إدارة الديون", 
        "📈 التقارير",
        "⚙️ الإعدادات"
    ]
    
    choice = st.sidebar.selectbox("القائمة", menu_options)
    
    if st.sidebar.button("🚪 تسجيل الخروج"):
        st.session_state.auth.log_activity(user_id, "LOGOUT", "users", user_id, "تسجيل خروج")
        st.session_state.user = None
        st.rerun()
    
    if choice == "📊 لوحة التحكم":
        show_admin_stats()
    elif choice == "👥 إدارة المستخدمين":
        manage_users()
    elif choice == "💼 إدارة العملاء":
        manage_customers(user_id, True)
    elif choice == "💰 إدارة الديون":
        manage_debts(user_id, True)
    elif choice == "📈 التقارير":
        show_reports(user_id, True)
    elif choice == "⚙️ الإعدادات":
        show_settings()

def user_dashboard(user_id):
    st.sidebar.title(f"👤 {st.session_state.user[4]}")
    st.sidebar.info("وضع المستخدم")
    
    menu_options = [
        "📊 لوحتي", 
        "👥 عملائي", 
        "💰 ديوني", 
        "📈 تقاريري"
    ]
    
    choice = st.sidebar.selectbox("القائمة", menu_options)
    
    if st.sidebar.button("🚪 تسجيل الخروج"):
        st.session_state.auth.log_activity(user_id, "LOGOUT", "users", user_id, "تسجيل خروج")
        st.session_state.user = None
        st.rerun()
    
    if choice == "📊 لوحتي":
        show_user_stats(user_id)
    elif choice == "👥 عملائي":
        manage_customers(user_id, False)
    elif choice == "💰 ديوني":
        manage_debts(user_id, False)
    elif choice == "📈 تقاريري":
        show_reports(user_id, False)

# =============================================
# 📈 الإحصائيات
# =============================================

def show_admin_stats():
    st.title("📊 لوحة تحكم المدير")
    
    cursor = st.session_state.db.conn.cursor()
    
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        cursor.execute("SELECT COUNT(*) FROM users WHERE is_active = 1")
        users_count = cursor.fetchone()[0]
        st.metric("👥 المستخدمون", users_count)
    
    with col2:
        cursor.execute("SELECT COUNT(*) FROM customers")
        customers_count = cursor.fetchone()[0]
        st.metric("👤 العملاء", customers_count)
    
    with col3:
        cursor.execute("SELECT COUNT(*) FROM debts")
        debts_count = cursor.fetchone()[0]
        st.metric("💰 الديون", debts_count)
    
    with col4:
        cursor.execute("SELECT SUM(amount) FROM debts WHERE status = 'unpaid'")
        total_debts = cursor.fetchone()[0] or 0
        st.metric("💵 القيمة الإجمالية", f"{total_debts:,.2f} ريال")
    
    # طلبات التسجيل المعلقة
    st.subheader("📋 طلبات التسجيل المعلقة")
    cursor.execute("SELECT COUNT(*) FROM pending_users WHERE status = 'pending'")
    pending_count = cursor.fetchone()[0]
    
    if pending_count > 0:
        st.warning(f"هناك {pending_count} طلب تسجيل بانتظار الموافقة")
        if st.button("عرض طلبات التسجيل"):
            show_pending_registrations()
    else:
        st.success("لا توجد طلبات تسجيل معلقة")

def show_user_stats(user_id):
    st.title("📊 لوحتي الشخصية")
    
    cursor = st.session_state.db.conn.cursor()
    
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        cursor.execute("SELECT COUNT(*) FROM customers WHERE user_id = ?", (user_id,))
        my_customers = cursor.fetchone()[0]
        st.metric("👤 عملائي", my_customers)
    
    with col2:
        cursor.execute("SELECT COUNT(*) FROM debts WHERE user_id = ?", (user_id,))
        my_debts = cursor.fetchone()[0]
        st.metric("💰 ديوني", my_debts)
    
    with col3:
        cursor.execute("SELECT SUM(amount) FROM debts WHERE user_id = ? AND status = 'unpaid'", (user_id,))
        my_total_debts = cursor.fetchone()[0] or 0
        st.metric("💵 إجمالي المبالغ", f"{my_total_debts:,.2f} ريال")
    
    with col4:
        cursor.execute('''
            SELECT COUNT(*) FROM debts 
            WHERE user_id = ? AND status = 'unpaid' 
            AND due_date IS NOT NULL 
            AND due_date <= date('now', '+7 days')
        ''', (user_id,))
        due_soon = cursor.fetchone()[0]
        st.metric("⏰ مستحقة قريباً", due_soon)

# =============================================
# 👥 إدارة المستخدمين
# =============================================

def manage_users():
    st.title("👥 إدارة المستخدمين")
    
    tab1, tab2, tab3 = st.tabs(["المستخدمون النشطون", "طلبات التسجيل", "إضافة مستخدم"])
    
    with tab1:
        cursor = st.session_state.db.conn.cursor()
        cursor.execute('''
            SELECT id, username, full_name, role, phone, email, last_login
            FROM users WHERE is_active = 1 ORDER BY created_at DESC
        ''')
        users = cursor.fetchall()
        
        if users:
            df_users = pd.DataFrame(users, columns=['ID', 'اسم المستخدم', 'الاسم الكامل', 'الدور', 'الهاتف', 'البريد', 'آخر دخول'])
            st.dataframe(df_users, use_container_width=True)
        else:
            st.info("لا يوجد مستخدمين")
    
    with tab2:
        show_pending_registrations()
    
    with tab3:
        with st.form("add_user_form"):
            st.subheader("إضافة مستخدم جديد")
            col1, col2 = st.columns(2)
            
            with col1:
                username = st.text_input("اسم المستخدم")
                full_name = st.text_input("الاسم الكامل")
                phone = st.text_input("رقم الهاتف")
            
            with col2:
                email = st.text_input("البريد الإلكتروني")
                role = st.selectbox("الدور", ["user", "admin"])
                password = st.text_input("كلمة المرور", value="123456")
            
            if st.form_submit_button("إضافة المستخدم"):
                if username and full_name:
                    hashed_password = st.session_state.db.hash_password(password)
                    cursor = st.session_state.db.conn.cursor()
                    
                    try:
                        cursor.execute('''
                            INSERT INTO users (username, password, role, full_name, phone, email, created_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                        ''', (username, hashed_password, role, full_name, phone, email, datetime.now().isoformat()))
                        
                        st.session_state.db.conn.commit()
                        user_id = cursor.lastrowid
                        
                        st.session_state.auth.log_activity(st.session_state.user[0], "ADD_USER", "users", user_id, f"إضافة مستخدم: {username}")
                        st.success(f"✅ تم إضافة المستخدم بنجاح! كلمة المرور: {password}")
                        st.rerun()
                    except Exception as e:
                        st.error(f"❌ فشل في إضافة المستخدم: {e}")
                else:
                    st.error("❌ يرجى ملء جميع الحقول المطلوبة!")

def show_pending_registrations():
    cursor = st.session_state.db.conn.cursor()
    cursor.execute('''
        SELECT id, username, full_name, phone, email, created_at
        FROM pending_users 
        WHERE status = 'pending'
        ORDER BY created_at DESC
    ''')
    
    pending_users = cursor.fetchall()
    
    if not pending_users:
        st.info("لا توجد طلبات تسجيل معلقة")
        return
    
    for user in pending_users:
        user_id, username, full_name, phone, email, created_at = user
        
        with st.expander(f"📋 {full_name} (@{username})"):
            st.write(f"**الهاتف:** {phone or 'لا يوجد'}")
            st.write(f"**البريد:** {email or 'لا يوجد'}")
            st.write(f"**تاريخ الطلب:** {created_at[:16]}")
            
            col1, col2 = st.columns(2)
            
            with col1:
                if st.button("✅ قبول", key=f"accept_{user_id}"):
                    approve_user_registration(user_id)
                    st.rerun()
            
            with col2:
                if st.button("❌ رفض", key=f"reject_{user_id}"):
                    reject_user_registration(user_id)
                    st.rerun()

def approve_user_registration(pending_user_id):
    cursor = st.session_state.db.conn.cursor()
    
    try:
        cursor.execute('SELECT * FROM pending_users WHERE id = ?', (pending_user_id,))
        pending_user = cursor.fetchone()
        
        if not pending_user:
            st.error("❌ المستخدم غير موجود!")
            return
        
        # إنشاء المستخدم في النظام
        cursor.execute('''
            INSERT INTO users (username, password, role, full_name, phone, email, created_at)
            VALUES (?, ?, 'user', ?, ?, ?, ?)
        ''', (pending_user[1], pending_user[2], pending_user[3], pending_user[4], pending_user[5], datetime.now().isoformat()))
        
        # تحديث حالة الطلب
        cursor.execute('UPDATE pending_users SET status = "approved" WHERE id = ?', (pending_user_id,))
        
        st.session_state.db.conn.commit()
        st.success(f"✅ تم تفعيل المستخدم {pending_user[3]} بنجاح!")
        
    except Exception as e:
        st.error(f"❌ خطأ في تفعيل المستخدم: {e}")

def reject_user_registration(pending_user_id):
    cursor = st.session_state.db.conn.cursor()
    
    try:
        cursor.execute('DELETE FROM pending_users WHERE id = ?', (pending_user_id,))
        st.session_state.db.conn.commit()
        st.success("✅ تم رفض طلب التسجيل")
        
    except Exception as e:
        st.error(f"❌ خطأ في رفض الطلب: {e}")

# =============================================
# 💼 إدارة العملاء
# =============================================

def manage_customers(user_id, is_admin=False):
    st.title("💼 إدارة العملاء")
    
    if not is_admin:
        with st.expander("➕ إضافة عميل جديد", expanded=True):
            with st.form("add_customer_form"):
                col1, col2 = st.columns(2)
                
                with col1:
                    name = st.text_input("اسم العميل")
                    phone = st.text_input("رقم الهاتف")
                
                with col2:
                    email = st.text_input("البريد الإلكتروني")
                    address = st.text_input("العنوان")
                
                notes = st.text_area("ملاحظات")
                
                if st.form_submit_button("إضافة العميل"):
                    if name:
                        cursor = st.session_state.db.conn.cursor()
                        
                        try:
                            cursor.execute('''
                                INSERT INTO customers (name, phone, email, address, user_id, notes, created_at)
                                VALUES (?, ?, ?, ?, ?, ?, ?)
                            ''', (name, phone, email, address, user_id, notes, datetime.now().isoformat()))
                            
                            st.session_state.db.conn.commit()
                            customer_id = cursor.lastrowid
                            
                            st.session_state.auth.log_activity(user_id, "ADD_CUSTOMER", "customers", customer_id, f"إضافة عميل: {name}")
                            st.success("✅ تم إضافة العميل بنجاح!")
                            st.rerun()
                        except Exception as e:
                            st.error(f"❌ فشل في إضافة العميل: {e}")
                    else:
                        st.error("❌ يرجى إدخال اسم العميل!")
    
    # عرض العملاء
    cursor = st.session_state.db.conn.cursor()
    
    if is_admin:
        cursor.execute('''
            SELECT c.id, c.name, c.phone, c.email, u.full_name, c.created_at
            FROM customers c
            LEFT JOIN users u ON c.user_id = u.id
            ORDER BY c.created_at DESC
        ''')
        customers = cursor.fetchall()
        
        if customers:
            df_customers = pd.DataFrame(customers, columns=['ID', 'الاسم', 'الهاتف', 'البريد', 'المستخدم', 'تاريخ الإضافة'])
            st.dataframe(df_customers, use_container_width=True)
        else:
            st.info("لا يوجد عملاء في النظام")
    else:
        cursor.execute('''
            SELECT id, name, phone, email, address, notes, created_at
            FROM customers 
            WHERE user_id = ?
            ORDER BY created_at DESC
        ''', (user_id,))
        customers = cursor.fetchall()
        
        if customers:
            df_customers = pd.DataFrame(customers, columns=['ID', 'الاسم', 'الهاتف', 'البريد', 'العنوان', 'ملاحظات', 'تاريخ الإضافة'])
            st.dataframe(df_customers, use_container_width=True)
        else:
            st.info("لا يوجد عملاء")

# =============================================
# 💰 إدارة الديون
# =============================================

def manage_debts(user_id, is_admin=False):
    st.title("💰 إدارة الديون")
    
    if not is_admin:
        with st.expander("➕ إضافة دين جديد", expanded=True):
            cursor = st.session_state.db.conn.cursor()
            cursor.execute("SELECT id, name FROM customers WHERE user_id = ?", (user_id,))
            customers = cursor.fetchall()
            
            if customers:
                customer_options = {f"{name}": id for id, name in customers}
                
                with st.form("add_debt_form"):
                    col1, col2 = st.columns(2)
                    
                    with col1:
                        customer_name = st.selectbox("اختر العميل", list(customer_options.keys()))
                        amount = st.number_input("المبلغ", min_value=0.0, step=0.01)
                        debt_type = st.selectbox("نوع الدين", ["لدي", "علي"])
                    
                    with col2:
                        date = st.date_input("التاريخ", datetime.now())
                        due_date = st.date_input("موعد الاستحقاق (اختياري)", value=None)
                        description = st.text_input("الوصف")
                    
                    if st.form_submit_button("إضافة الدين"):
                        customer_id = customer_options[customer_name]
                        debt_type_en = "debt_to" if debt_type == "لدي" else "debt_from"
                        
                        try:
                            cursor.execute('''
                                INSERT INTO debts (customer_id, amount, debt_type, date, due_date, status, user_id, description, created_at)
                                VALUES (?, ?, ?, ?, ?, 'unpaid', ?, ?, ?)
                            ''', (customer_id, amount, debt_type_en, date.isoformat(), 
                                  due_date.isoformat() if due_date else None, user_id, description, datetime.now().isoformat()))
                            
                            st.session_state.db.conn.commit()
                            debt_id = cursor.lastrowid
                            
                            st.session_state.auth.log_activity(user_id, "ADD_DEBT", "debts", debt_id, f"إضافة دين: {amount} ريال")
                            st.success("✅ تم إضافة الدين بنجاح!")
                            st.rerun()
                        except Exception as e:
                            st.error(f"❌ فشل في إضافة الدين: {e}")
            else:
                st.warning("⚠️ يجب إضافة عملاء أولاً قبل إضافة الديون")
    
    # عرض الديون
    cursor = st.session_state.db.conn.cursor()
    
    if is_admin:
        cursor.execute('''
            SELECT d.id, c.name, d.amount, d.debt_type, d.status, u.full_name, d.created_at
            FROM debts d
            LEFT JOIN customers c ON d.customer_id = c.id
            LEFT JOIN users u ON d.user_id = u.id
            ORDER BY d.created_at DESC
        ''')
        debts = cursor.fetchall()
        
        if debts:
            df_debts = pd.DataFrame(debts, columns=['ID', 'العميل', 'المبلغ', 'النوع', 'الحالة', 'المستخدم', 'التاريخ'])
            df_debts['النوع'] = df_debts['النوع'].apply(lambda x: 'لدي' if x == 'debt_to' else 'علي')
            df_debts['الحالة'] = df_debts['الحالة'].apply(lambda x: '🟢 مسددة' if x == 'paid' else '🔴 غير مسددة')
            st.dataframe(df_debts, use_container_width=True)
        else:
            st.info("لا يوجد ديون في النظام")
    else:
        cursor.execute('''
            SELECT d.id, c.name, d.amount, d.debt_type, d.status, d.date, d.due_date, d.description
            FROM debts d
            LEFT JOIN customers c ON d.customer_id = c.id
            WHERE d.user_id = ?
            ORDER BY d.created_at DESC
        ''', (user_id,))
        debts = cursor.fetchall()
        
        if debts:
            df_debts = pd.DataFrame(debts, columns=['ID', 'العميل', 'المبلغ', 'النوع', 'الحالة', 'التاريخ', 'الاستحقاق', 'الوصف'])
            df_debts['النوع'] = df_debts['النوع'].apply(lambda x: 'لدي' if x == 'debt_to' else 'علي')
            df_debts['الحالة'] = df_debts['الحالة'].apply(lambda x: '🟢 مسددة' if x == 'paid' else '🔴 غير مسددة')
            st.dataframe(df_debts, use_container_width=True)
        else:
            st.info("لا يوجد ديون")

# =============================================
# 📈 التقارير
# =============================================

def show_reports(user_id, is_admin=False):
    st.title("📈 التقارير والإحصائيات")
    
    if is_admin:
        cursor = st.session_state.db.conn.cursor()
        
        # إحصائيات الديون
        cursor.execute('''
            SELECT 
                COUNT(*) as total_debts,
                SUM(amount) as total_amount,
                SUM(CASE WHEN status = 'paid' THEN amount ELSE 0 END) as paid_amount,
                SUM(CASE WHEN status = 'unpaid' THEN amount ELSE 0 END) as unpaid_amount,
                COUNT(CASE WHEN status = 'paid' THEN 1 END) as paid_count,
                COUNT(CASE WHEN status = 'unpaid' THEN 1 END) as unpaid_count
            FROM debts
        ''')
        
        stats = cursor.fetchone()
        
        if stats:
            total_debts, total_amount, paid_amount, unpaid_amount, paid_count, unpaid_count = stats
            
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("إجمالي الديون", total_debts)
            with col2:
                st.metric("الديون المسددة", paid_count)
            with col3:
                st.metric("الديون غير المسددة", unpaid_count)
            with col4:
                st.metric("نسبة السداد", f"{(paid_count/total_debts*100) if total_debts > 0 else 0:.1f}%")
            
            # مخطط دائري
            if total_debts > 0:
                fig = px.pie(
                    names=['مسددة', 'غير مسددة'], 
                    values=[paid_count, unpaid_count],
                    title='توزيع الديون حسب الحالة',
                    color_discrete_sequence=['green', 'red']
                )
                st.plotly_chart(fig, use_container_width=True)
    else:
        cursor = st.session_state.db.conn.cursor()
        
        cursor.execute('''
            SELECT 
                COUNT(*) as total_debts,
                SUM(amount) as total_amount,
                SUM(CASE WHEN status = 'paid' THEN amount ELSE 0 END) as paid_amount,
                SUM(CASE WHEN status = 'unpaid' THEN amount ELSE 0 END) as unpaid_amount
            FROM debts
            WHERE user_id = ?
        ''', (user_id,))
        
        stats = cursor.fetchone()
        
        if stats:
            total_debts, total_amount, paid_amount, unpaid_amount = stats
            
            col1, col2 = st.columns(2)
            with col1:
                st.metric("إجمالي ديوني", total_debts)
            with col2:
                st.metric("القيمة الإجمالية", f"{total_amount or 0:,.2f} ريال")
            
            col3, col4 = st.columns(2)
            with col3:
                st.metric("المسدد", f"{paid_amount or 0:,.2f} ريال")
            with col4:
                st.metric("غير المسدد", f"{unpaid_amount or 0:,.2f} ريال")

# =============================================
# ⚙️ الإعدادات
# =============================================

def show_settings():
    st.title("⚙️ إعدادات النظام")
    
    st.subheader("معلومات النظام")
    st.info("""
    **معلومات التطبيق:**
    - الإصدار: 1.0
    - نوع قاعدة البيانات: SQLite (في الذاكرة)
    - حالة الخادم: 🟢 نشط
    - المطور: نظام إدارة الديون
    """)
    
    st.subheader("تعليمات الاستخدام")
    st.write("""
    1. **للمدير:** يمكنك إدارة جميع المستخدمين والعملاء والديون
    2. **للمستخدم:** يمكنك إدارة عملائك وديونك فقط
    3. **التسجيل:** يمكن للمستخدمين الجدد طلب إنشاء حسابات
    4. **التقارير:** متاحة للمدير والمستخدمين مع إحصائيات مختلفة
    """)

# =============================================
# 🚀 التطبيق الرئيسي
# =============================================

def main():
    # تهيئة الأنظمة
    if 'db' not in st.session_state:
        st.session_state.db = Database()
    
    if 'auth' not in st.session_state:
        st.session_state.auth = AuthSystem(st.session_state.db)
    
    if 'user' not in st.session_state:
        st.session_state.user = None
    
    # تشغيل التطبيق
    if st.session_state.user is None:
        login_page()
    else:
        user_id = st.session_state.user[0]
        is_admin = st.session_state.user[3] == 'admin'
        dashboard(user_id, is_admin)

if __name__ == "__main__":
    main()
import telebot
from telebot import types
import psycopg2
from psycopg2 import Error
from datetime import datetime, timedelta
import os
from functools import wraps

BOT_TOKEN = os.environ.get("BOT_TOKEN")
DB_URI = os.environ.get("DB_URI")
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")

bot = telebot.TeleBot(BOT_TOKEN)

user_sessions = {}


def check_login(chat_id):
    return user_sessions.get(chat_id, False)


def login_required(func):
    @wraps(func)
    def wrapper(message, *args, **kwargs):
        if not check_login(message.chat.id):
            bot.send_message(message.chat.id, "لطفاً ابتدا وارد سیستم شوید.")
            ask_for_username(message)
            return
        return func(message, *args, **kwargs)

    return wrapper


def get_db_connection():
    try:
        connection = psycopg2.connect(DB_URI)
        return connection
    except Error as e:
        print(f"خطا در اتصال به پایگاه داده: {e}")
        return None


def create_tables():
    conn = get_db_connection()
    if conn is None:
        return
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS patient (
                patient_id SERIAL PRIMARY KEY,
                national_code CHAR(10) NOT NULL UNIQUE
                    CHECK (national_code ~ '^[0-9]{10}$'),
                first_name VARCHAR(50) NOT NULL,
                last_name VARCHAR(50) NOT NULL,
                gender VARCHAR(10) NOT NULL
                    CHECK (gender IN ('male', 'female')),
                registration_date DATE NOT NULL DEFAULT CURRENT_DATE,
                birth_year INTEGER NOT NULL
                    CHECK (birth_year BETWEEN 1200 AND 1406),
                birth_month INTEGER NOT NULL
                    CHECK (birth_month BETWEEN 1 AND 12),
                birth_day INTEGER NOT NULL
                    CHECK (birth_day BETWEEN 1 AND 31),
                city VARCHAR(50) NOT NULL
            );
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS doctor (
                doctor_id SERIAL PRIMARY KEY,
                national_code CHAR(10) NOT NULL UNIQUE
                    CHECK (national_code ~ '^[0-9]{10}$'),
                first_name VARCHAR(50) NOT NULL,
                last_name VARCHAR(50) NOT NULL,
                medical_number VARCHAR(20) NOT NULL UNIQUE,
                work_schedule VARCHAR(100),
                start_date DATE,
                gender VARCHAR(10) NOT NULL
                    CHECK (gender IN ('male', 'female'))
            );
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS department (
                department_id SERIAL PRIMARY KEY,
                name VARCHAR(100) NOT NULL UNIQUE,
                department_type VARCHAR(50) NOT NULL,
                location VARCHAR(100),
                room_count INTEGER NOT NULL DEFAULT 0 CHECK (room_count >= 0),
                bed_count INTEGER NOT NULL DEFAULT 0 CHECK (bed_count >= 0),
                is_active BOOLEAN NOT NULL DEFAULT TRUE
            );
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS doctor_department (
                department_id INTEGER NOT NULL
                    REFERENCES department (department_id) ON DELETE CASCADE,
                doctor_id INTEGER NOT NULL
                    REFERENCES doctor (doctor_id) ON DELETE CASCADE,
                PRIMARY KEY (department_id, doctor_id)
            );
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS appointment (
                appointment_id SERIAL PRIMARY KEY,
                appointment_time TIMESTAMP NOT NULL,
                booking_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                visit_time TIMESTAMP,
                status VARCHAR(20) NOT NULL DEFAULT 'booked'
                    CHECK (status IN ('booked', 'confirmed', 'completed',
                                      'cancelled', 'patient_absent')),
                patient_id INTEGER NOT NULL
                    REFERENCES patient (patient_id) ON DELETE CASCADE,
                doctor_id INTEGER NOT NULL
                    REFERENCES doctor (doctor_id) ON DELETE CASCADE,
                UNIQUE (doctor_id, appointment_time)
            );
            """
        )
        conn.commit()
        print("جداول با موفقیت ایجاد یا بررسی شدند.")
        cur.close()
    except Error as e:
        print(f"خطا در ایجاد جداول: {e}")
    finally:
        if conn:
            conn.close()


def login_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    btn = types.KeyboardButton("ورود به سیستم")
    markup.add(btn)
    return markup


def main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    btn1 = types.KeyboardButton("نمایش پزشک‌ها")
    btn2 = types.KeyboardButton("نمایش بیماران")
    btn3 = types.KeyboardButton("اضافه کردن پزشک")
    btn4 = types.KeyboardButton("اضافه کردن بیمار")
    btn5 = types.KeyboardButton("ثبت نوبت")
    btn6 = types.KeyboardButton("لغو نوبت")
    btn7 = types.KeyboardButton("جستجوی پزشک")
    btn8 = types.KeyboardButton("وضعیت نوبت‌ها")
    btn9 = types.KeyboardButton("خروج از سیستم")
    markup.add(btn1, btn2, btn3, btn4, btn5, btn6, btn7, btn8, btn9)
    return markup


def search_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    btn1 = types.KeyboardButton("جستجو با نام پزشک")
    btn2 = types.KeyboardButton("جستجو با بخش")
    btn3 = types.KeyboardButton("بازگشت به منوی اصلی")
    markup.add(btn1, btn2, btn3)
    return markup


@bot.message_handler(commands=["start", "login"])
def start_command(message):
    chat_id = message.chat.id
    if check_login(chat_id):
        send_welcome(message)
        return
    welcome_text = """
به سیستم مدیریت بیمارستان خوش آمدید!
لطفاً برای ادامه وارد سیستم شوید.
برای ورود دکمه زیر را فشار دهید:
"""
    bot.send_message(chat_id, welcome_text, reply_markup=login_menu())


@bot.message_handler(func=lambda message: message.text == "ورود به سیستم")
def ask_for_username(message):
    chat_id = message.chat.id
    msg = bot.send_message(
        chat_id, "نام کاربری را وارد کنید:", reply_markup=types.ReplyKeyboardRemove()
    )
    bot.register_next_step_handler(msg, process_username)


def process_username(message):
    chat_id = message.chat.id
    username = message.text.strip()
    if "temp_data" not in user_sessions:
        user_sessions["temp_data"] = {}
    user_sessions["temp_data"][chat_id] = {"username": username}
    msg = bot.send_message(chat_id, "رمز عبور را وارد کنید:")
    bot.register_next_step_handler(msg, process_password, username)


def process_password(message, username):
    chat_id = message.chat.id
    password = message.text.strip()
    if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
        user_sessions[chat_id] = True
        bot.send_message(chat_id, "ورود موفقیت‌آمیز بود!")
        send_welcome(message)
    else:
        bot.send_message(chat_id, "نام کاربری یا رمز عبور اشتباه است.")
        ask_for_username(message)


@bot.message_handler(func=lambda message: message.text == "خروج از سیستم")
@login_required
def logout_command(message):
    chat_id = message.chat.id
    if chat_id in user_sessions:
        del user_sessions[chat_id]
    if "temp_data" in user_sessions and chat_id in user_sessions["temp_data"]:
        del user_sessions["temp_data"][chat_id]
    bot.send_message(chat_id, "از سیستم خارج شدید.", reply_markup=login_menu())


@bot.message_handler(commands=["menu", "help"])
@login_required
def send_welcome(message):
    chat_id = message.chat.id
    welcome_text = """
سیستم مدیریت بیمارستان
لطفاً یکی از گزینه‌های زیر را انتخاب کنید:
"""
    bot.send_message(chat_id, welcome_text, reply_markup=main_menu())


@bot.message_handler(func=lambda message: message.text == "نمایش پزشک‌ها")
@login_required
def show_doctors(message):
    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "خطا در اتصال به پایگاه داده.")
        return
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT d.doctor_id, d.first_name, d.last_name,
                   d.medical_number, dep.name
            FROM doctor d
            LEFT JOIN doctor_department dd ON dd.doctor_id = d.doctor_id
            LEFT JOIN department dep ON dep.department_id = dd.department_id
            ORDER BY d.doctor_id
            """
        )
        doctors = cur.fetchall()
        if not doctors:
            bot.send_message(message.chat.id, "هیچ پزشکی ثبت نشده است.")
            return
        response = "لیست پزشک‌ها:\n\n"
        for doctor in doctors:
            response += f"{doctor[1]} {doctor[2]}\n"
            response += f"شماره نظام پزشکی: {doctor[3]}\n"
            response += f"بخش: {doctor[4] or 'ثبت نشده'}\n"
            response += f"کد پزشک: {doctor[0]}\n"
            response += "-" * 30 + "\n"
        bot.send_message(message.chat.id, response)
        cur.close()
    except Error as e:
        bot.send_message(message.chat.id, f"خطا در دریافت اطلاعات: {e}")
    finally:
        if conn:
            conn.close()


@bot.message_handler(func=lambda message: message.text == "نمایش بیماران")
@login_required
def show_patients(message):
    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "خطا در اتصال به پایگاه داده.")
        return
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT patient_id, first_name, last_name, gender, city
            FROM patient
            ORDER BY patient_id
            """
        )
        patients = cur.fetchall()
        if not patients:
            bot.send_message(message.chat.id, "هیچ بیماری ثبت نشده است.")
            return
        response = "لیست بیماران:\n\n"
        for patient in patients:
            response += f"{patient[1]} {patient[2]}\n"
            response += f"جنسیت: {patient[3]}\n"
            response += f"شهر: {patient[4]}\n"
            response += f"کد بیمار: {patient[0]}\n"
            response += "-" * 30 + "\n"
        bot.send_message(message.chat.id, response)
        cur.close()
    except Error as e:
        bot.send_message(message.chat.id, f"خطا در دریافت اطلاعات: {e}")
    finally:
        if conn:
            conn.close()


@bot.message_handler(func=lambda message: message.text == "اضافه کردن بیمار")
@login_required
def add_patient_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً نام بیمار را وارد کنید:")
    bot.register_next_step_handler(msg, process_patient_first_name)


def process_patient_first_name(message):
    chat_id = message.chat.id
    first_name = message.text.strip()
    if not first_name or len(first_name) < 2:
        bot.send_message(chat_id, "نام وارد شده معتبر نیست. لطفاً دوباره تلاش کنید.")
        return
    msg = bot.send_message(chat_id, "لطفاً نام خانوادگی بیمار را وارد کنید:")
    bot.register_next_step_handler(msg, process_patient_last_name, first_name)


def process_patient_last_name(message, first_name):
    chat_id = message.chat.id
    last_name = message.text.strip()
    msg = bot.send_message(chat_id, "لطفاً کد ملی بیمار را وارد کنید:")
    bot.register_next_step_handler(
        msg, process_patient_national_code, first_name, last_name
    )


def process_patient_national_code(message, first_name, last_name):
    chat_id = message.chat.id
    national_code = message.text.strip()
    msg = bot.send_message(chat_id, "لطفاً جنسیت بیمار را وارد کنید: male یا female")
    bot.register_next_step_handler(
        msg, process_patient_gender, first_name, last_name, national_code
    )


def process_patient_gender(message, first_name, last_name, national_code):
    chat_id = message.chat.id
    gender = message.text.strip().lower()
    if gender not in ("male", "female"):
        bot.send_message(chat_id, "جنسیت باید male یا female باشد.")
        return
    msg = bot.send_message(chat_id, "لطفاً شهر بیمار را وارد کنید:")
    bot.register_next_step_handler(
        msg, process_patient_city, first_name, last_name, national_code, gender
    )


def process_patient_city(message, first_name, last_name, national_code, gender):
    chat_id = message.chat.id
    city = message.text.strip()
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO patient
                (national_code, first_name, last_name, gender,
                 registration_date, birth_year, birth_month, birth_day, city)
            VALUES (%s, %s, %s, %s, CURRENT_DATE, 1380, 1, 1, %s)
            RETURNING patient_id
            """,
            (national_code, first_name, last_name, gender, city),
        )
        patient_id = cur.fetchone()[0]
        conn.commit()
        bot.send_message(
            chat_id, f"بیمار جدید با موفقیت ثبت شد!\nکد بیمار: {patient_id}"
        )
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f"خطا در ثبت بیمار: {e}")
    finally:
        if conn:
            conn.close()


@bot.message_handler(func=lambda message: message.text == "اضافه کردن پزشک")
@login_required
def add_doctor_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً نام پزشک را وارد کنید:")
    bot.register_next_step_handler(msg, process_doctor_first_name)


def process_doctor_first_name(message):
    chat_id = message.chat.id
    first_name = message.text.strip()
    if not first_name or len(first_name) < 2:
        bot.send_message(chat_id, "نام وارد شده معتبر نیست.")
        return
    msg = bot.send_message(chat_id, "لطفاً نام خانوادگی پزشک را وارد کنید:")
    bot.register_next_step_handler(msg, process_doctor_last_name, first_name)


def process_doctor_last_name(message, first_name):
    chat_id = message.chat.id
    last_name = message.text.strip()
    msg = bot.send_message(chat_id, "لطفاً کد ملی پزشک را وارد کنید:")
    bot.register_next_step_handler(
        msg, process_doctor_national_code, first_name, last_name
    )


def process_doctor_national_code(message, first_name, last_name):
    chat_id = message.chat.id
    national_code = message.text.strip()
    msg = bot.send_message(chat_id, "لطفاً شماره نظام پزشکی را وارد کنید:")
    bot.register_next_step_handler(
        msg, process_doctor_medical_number, first_name, last_name, national_code
    )


def process_doctor_medical_number(message, first_name, last_name, national_code):
    chat_id = message.chat.id
    medical_number = message.text.strip()
    msg = bot.send_message(chat_id, "لطفاً جنسیت پزشک را وارد کنید: male یا female")
    bot.register_next_step_handler(
        msg,
        process_doctor_gender,
        first_name,
        last_name,
        national_code,
        medical_number,
    )


def process_doctor_gender(message, first_name, last_name, national_code, medical_number):
    chat_id = message.chat.id
    gender = message.text.strip().lower()
    if gender not in ("male", "female"):
        bot.send_message(chat_id, "جنسیت باید male یا female باشد.")
        return
    msg = bot.send_message(
        chat_id,
        "لطفاً کد بخش را وارد کنید:\n"
        "1: Cardiology\n2: Orthopedics\n3: Neurology\n4: Emergency",
    )
    bot.register_next_step_handler(
        msg,
        process_doctor_department,
        first_name,
        last_name,
        national_code,
        medical_number,
        gender,
    )


def process_doctor_department(
    message, first_name, last_name, national_code, medical_number, gender
):
    chat_id = message.chat.id
    department_id = message.text.strip()
    if not department_id.isdigit():
        bot.send_message(chat_id, "کد بخش باید عدد باشد.")
        return
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO doctor
                (national_code, first_name, last_name, medical_number,
                 work_schedule, start_date, gender)
            VALUES (%s, %s, %s, %s, '08:00-16:00', CURRENT_DATE, %s)
            RETURNING doctor_id
            """,
            (national_code, first_name, last_name, medical_number, gender),
        )
        doctor_id = cur.fetchone()[0]
        cur.execute(
            """
            INSERT INTO doctor_department (department_id, doctor_id)
            VALUES (%s, %s)
            """,
            (int(department_id), doctor_id),
        )
        conn.commit()
        bot.send_message(
            chat_id, f"پزشک جدید با موفقیت ثبت شد!\nکد پزشک: {doctor_id}"
        )
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f"خطا در ثبت پزشک: {e}")
    finally:
        if conn:
            conn.close()


@bot.message_handler(func=lambda message: message.text == "ثبت نوبت")
@login_required
def add_appointment_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً کد بیمار را وارد کنید:")
    bot.register_next_step_handler(msg, process_appointment_patient_id)


def process_appointment_patient_id(message):
    chat_id = message.chat.id
    patient_id = message.text.strip()
    if not patient_id.isdigit():
        bot.send_message(chat_id, "کد بیمار باید عدد باشد.")
        return
    msg = bot.send_message(chat_id, "لطفاً کد پزشک را وارد کنید:")
    bot.register_next_step_handler(msg, process_appointment_doctor_id, patient_id)


def process_appointment_doctor_id(message, patient_id):
    chat_id = message.chat.id
    doctor_id = message.text.strip()
    if not doctor_id.isdigit():
        bot.send_message(chat_id, "کد پزشک باید عدد باشد.")
        return
    msg = bot.send_message(
        chat_id,
        "لطفاً زمان نوبت را با قالب YYYY-MM-DD HH:MM وارد کنید:\n"
        "مثال: 2026-12-30 10:00",
    )
    bot.register_next_step_handler(
        msg, process_appointment_time, patient_id, doctor_id
    )


def process_appointment_time(message, patient_id, doctor_id):
    chat_id = message.chat.id
    try:
        appointment_time = datetime.strptime(message.text.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        bot.send_message(chat_id, "قالب زمان نوبت درست نیست.")
        return
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT first_name, last_name FROM patient WHERE patient_id = %s",
            (int(patient_id),),
        )
        patient_info = cur.fetchone()
        if not patient_info:
            bot.send_message(chat_id, "بیماری با این کد یافت نشد.")
            return
        cur.execute(
            "SELECT first_name, last_name FROM doctor WHERE doctor_id = %s",
            (int(doctor_id),),
        )
        doctor_info = cur.fetchone()
        if not doctor_info:
            bot.send_message(chat_id, "پزشکی با این کد یافت نشد.")
            return
        cur.execute(
            """
            INSERT INTO appointment
                (appointment_time, booking_time, visit_time, status,
                 patient_id, doctor_id)
            VALUES (%s, CURRENT_TIMESTAMP, NULL, 'booked', %s, %s)
            RETURNING appointment_id
            """,
            (appointment_time, int(patient_id), int(doctor_id)),
        )
        appointment_id = cur.fetchone()[0]
        conn.commit()
        bot.send_message(
            chat_id,
            f"نوبت بیمار '{patient_info[0]} {patient_info[1]}' "
            f"با پزشک '{doctor_info[0]} {doctor_info[1]}' ثبت شد.\n"
            f"کد نوبت: {appointment_id}",
        )
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f"خطا در ثبت نوبت: {e}")
    finally:
        if conn:
            conn.close()


@bot.message_handler(func=lambda message: message.text == "لغو نوبت")
@login_required
def cancel_appointment_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً کد نوبت را وارد کنید:")
    bot.register_next_step_handler(msg, process_cancel_appointment)


def process_cancel_appointment(message):
    chat_id = message.chat.id
    appointment_id = message.text.strip()
    if not appointment_id.isdigit():
        bot.send_message(chat_id, "کد نوبت باید عدد باشد.")
        return
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT a.appointment_id, p.first_name, p.last_name,
                   d.first_name, d.last_name
            FROM appointment a
            JOIN patient p ON a.patient_id = p.patient_id
            JOIN doctor d ON a.doctor_id = d.doctor_id
            WHERE a.appointment_id = %s AND a.status != 'cancelled'
            """,
            (int(appointment_id),),
        )
        appointment = cur.fetchone()
        if not appointment:
            bot.send_message(chat_id, "نوبت فعالی با این کد یافت نشد.")
            return
        cur.execute(
            """
            UPDATE appointment
            SET status = 'cancelled'
            WHERE appointment_id = %s
            """,
            (appointment[0],),
        )
        conn.commit()
        bot.send_message(
            chat_id,
            f"نوبت بیمار '{appointment[1]} {appointment[2]}' "
            f"با پزشک '{appointment[3]} {appointment[4]}' لغو شد.",
        )
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f"خطا در لغو نوبت: {e}")
    finally:
        if conn:
            conn.close()


@bot.message_handler(func=lambda message: message.text == "جستجوی پزشک")
@login_required
def search_doctor_menu(message):
    bot.send_message(
        message.chat.id, "لطفاً نوع جستجو را انتخاب کنید:", reply_markup=search_menu()
    )


@bot.message_handler(func=lambda message: message.text == "جستجو با نام پزشک")
@login_required
def search_by_doctor_name_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً بخشی از نام پزشک را وارد کنید:")
    bot.register_next_step_handler(msg, search_by_doctor_name)


def search_by_doctor_name(message):
    chat_id = message.chat.id
    keyword = f"%{message.text.strip()}%"
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT doctor_id, first_name, last_name, medical_number
            FROM doctor
            WHERE first_name ILIKE %s OR last_name ILIKE %s
            ORDER BY doctor_id
            """,
            (keyword, keyword),
        )
        doctors = cur.fetchall()
        if not doctors:
            bot.send_message(chat_id, "پزشکی با این نام یافت نشد.")
            return
        response = f"نتایج جستجو برای '{message.text.strip()}':\n\n"
        for doctor in doctors:
            response += f"{doctor[1]} {doctor[2]}\n"
            response += f"شماره نظام پزشکی: {doctor[3]}\n"
            response += f"کد پزشک: {doctor[0]}\n"
            response += "-" * 30 + "\n"
        bot.send_message(chat_id, response)
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f"خطا در جستجو: {e}")
    finally:
        if conn:
            conn.close()


@bot.message_handler(func=lambda message: message.text == "جستجو با بخش")
@login_required
def search_by_department_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً نام بخش را وارد کنید:")
    bot.register_next_step_handler(msg, search_by_department)


def search_by_department(message):
    chat_id = message.chat.id
    keyword = f"%{message.text.strip()}%"
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT d.doctor_id, d.first_name, d.last_name,
                   d.medical_number, dep.name
            FROM doctor d
            JOIN doctor_department dd ON dd.doctor_id = d.doctor_id
            JOIN department dep ON dep.department_id = dd.department_id
            WHERE dep.name ILIKE %s
            ORDER BY d.doctor_id
            """,
            (keyword,),
        )
        doctors = cur.fetchall()
        if not doctors:
            bot.send_message(chat_id, "پزشکی در این بخش یافت نشد.")
            return
        response = f"نتایج جستجو برای بخش '{message.text.strip()}':\n\n"
        for doctor in doctors:
            response += f"{doctor[1]} {doctor[2]}\n"
            response += f"شماره نظام پزشکی: {doctor[3]}\n"
            response += f"بخش: {doctor[4]}\n"
            response += f"کد پزشک: {doctor[0]}\n"
            response += "-" * 30 + "\n"
        bot.send_message(chat_id, response)
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f"خطا در جستجو: {e}")
    finally:
        if conn:
            conn.close()


@bot.message_handler(func=lambda message: message.text == "وضعیت نوبت‌ها")
@login_required
def show_appointments(message):
    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "خطا در اتصال به پایگاه داده.")
        return
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT a.appointment_id, a.appointment_time, a.status,
                   p.first_name, p.last_name, d.first_name, d.last_name
            FROM appointment a
            JOIN patient p ON a.patient_id = p.patient_id
            JOIN doctor d ON a.doctor_id = d.doctor_id
            ORDER BY a.appointment_time
            """
        )
        appointments = cur.fetchall()
        if not appointments:
            bot.send_message(message.chat.id, "هیچ نوبتی ثبت نشده است.")
            return
        response = "وضعیت نوبت‌ها:\n\n"
        for appointment in appointments:
            appointment_time = appointment[1].strftime("%Y-%m-%d %H:%M")
            response += f"کد نوبت: {appointment[0]}\n"
            response += f"بیمار: {appointment[3]} {appointment[4]}\n"
            response += f"پزشک: {appointment[5]} {appointment[6]}\n"
            response += f"زمان نوبت: {appointment_time}\n"
            response += f"وضعیت: {appointment[2]}\n"
            response += "-" * 30 + "\n"
        bot.send_message(message.chat.id, response)
        cur.close()
    except Error as e:
        bot.send_message(message.chat.id, f"خطا در دریافت اطلاعات: {e}")
    finally:
        if conn:
            conn.close()


@bot.message_handler(func=lambda message: message.text == "بازگشت به منوی اصلی")
@login_required
def back_to_main_menu(message):
    send_welcome(message)


if __name__ == "__main__":
    create_tables()
    print("Running .....")
    bot.polling(none_stop=True)

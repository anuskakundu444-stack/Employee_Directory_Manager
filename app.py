import streamlit as st
import pandas as pd
import plotly.express as px
import hashlib
import secrets
import time
import zipfile
import qrcode
import cv2
import numpy as np
import shutil
import json
import os
from datetime import datetime, date
from pathlib import Path
from io import BytesIO
from PIL import Image, ImageOps

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image as PDFImage
)

BASE_DIR = Path(__file__).resolve().parent
USER_FILE = BASE_DIR / "users.json"
BACKUP_DIR = BASE_DIR / "backups"
EMPLOYEE_PHOTO_DIR = BASE_DIR / "employee_photos"
ACTIVITY_LOG_FILE = BASE_DIR / "activity_log.json"

def hash_password(password):

    salt = secrets.token_hex(16)

    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt.encode(),
        200000
    ).hex()

    return f"{salt}${password_hash}"


def verify_password(password, stored_password):

    try:
        salt, saved_hash = stored_password.split("$")

        password_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode(),
            salt.encode(),
            200000
        ).hex()

        return secrets.compare_digest(
            password_hash,
            saved_hash
        )

    except (ValueError, AttributeError):
        return False

def generate_captcha():

    characters = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

    return "".join(
        secrets.choice(characters)
        for _ in range(6)
    )

def load_users():

    if USER_FILE.exists():

        try:
            with open(USER_FILE, "r") as file:
                users = json.load(file)

            for username, user_data in users.items():

                # Support older accounts
                if isinstance(user_data, str):
                    users[username] = {
                        "password": user_data,
                        "role": "Admin",
                        "active": True
                    }

                # Ensure every account has a role and status
                elif isinstance(user_data, dict):
                    user_data.setdefault("role", "Admin")
                    user_data.setdefault("active", True)

            return users

        except (json.JSONDecodeError, OSError):
            return {}

    return {}

# ==========================================
# USER ROLE CONFIGURATION
# ==========================================

USER_ROLES = ["Admin", "HR", "Manager", "Employee"]

# ==========================================
# ROLE-BASED ACCESS PERMISSIONS
# ==========================================

ROLE_PERMISSIONS = {

    "Admin": [
        "*"  # Full access to every page
    ],

    "HR": [
        "🏠 Dashboard",
        "👤 My Profile",
        "📅 My Attendance",
        "📝 My Leave",
        "💰 My Salary",
        "📁 My Documents",
        "➕ Add Employee",
        "📋 Employee Directory",
        "🔍 Search Employee",
        "✏️ Update Employee",
        "🗑️ Delete Employee",
        "🪪 Employee ID Cards",
        "📷 QR Code Scanner",
        "📲 QR Attendance",
        "📅 Employee Attendance",
        "📝 Leave Management",
        "🏢 Department Management",
        "💰 Salary Management",
        "📄 PDF Reports",
        "📊 Excel Export",
        "📤 Import Employees",
        "🎉 Birthday & Anniversary"
    ],

    "Manager": [
        "🏠 Dashboard",
        "👤 My Profile",
        "📅 My Attendance",
        "📝 My Leave",
        "💰 My Salary",
        "📁 My Documents",
        "📋 Employee Directory",
        "🔍 Search Employee",
        "🪪 Employee ID Cards",
        "📷 QR Code Scanner",
        "📲 QR Attendance",
        "📅 Employee Attendance",
        "📝 Leave Management",
        "🎉 Birthday & Anniversary"
    ],

    "Employee": [
        "🏠 Dashboard",
        "👤 My Profile",
        "📅 My Attendance",
        "📝 My Leave",
        "💰 My Salary",
        "📁 My Documents"
    ]

}


def can_access_page(page):

    current_role = st.session_state.get(
        "user_role",
        "Employee"
    )

    allowed_pages = ROLE_PERMISSIONS.get(
        current_role,
        []
    )

    return (
        "*" in allowed_pages
        or page in allowed_pages
    )

def save_users(users):

    with open(USER_FILE, "w") as file:
        json.dump(users, file, indent=4)


def load_activity_log():

    if ACTIVITY_LOG_FILE.exists():

        try:
            with open(ACTIVITY_LOG_FILE, "r") as file:
                data = json.load(file)

            return data if isinstance(data, list) else []

        except (json.JSONDecodeError, OSError):
            return []

    return []


def save_activity_log(activity_log):

    with open(ACTIVITY_LOG_FILE, "w") as file:
        json.dump(activity_log, file, indent=4)

# ==========================================
# BACKUP GENERATOR
# ==========================================

BACKUP_FILES = [
    "employees.json",
    "departments.json",
    "attendance.json",
    "leaves.json",
    "salaries.json",
    "users.json",
    "activity_log.json"
]


def create_backup():

    backup_buffer = BytesIO()

    with zipfile.ZipFile(
        backup_buffer,
        "w",
        compression=zipfile.ZIP_DEFLATED
    ) as backup_zip:

        for filename in BACKUP_FILES:

            file_path = BASE_DIR / filename

            if file_path.exists():

                backup_zip.write(
                    file_path,
                    arcname=filename
                )

        # Include employee photographs in the backup

        if EMPLOYEE_PHOTO_DIR.exists():

            for photo_path in EMPLOYEE_PHOTO_DIR.iterdir():

                if (
                    photo_path.is_file()
                    and photo_path.suffix.lower()
                    in [".jpg", ".jpeg", ".png"]
                ):

                    backup_zip.write(
                        photo_path,
                        arcname=f"employee_photos/{photo_path.name}"
                    )

    backup_buffer.seek(0)

    return backup_buffer

def save_backup_copy():

    BACKUP_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    filename = (
        f"OrgSync_Backup_"
        f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
    )

    backup_path = BACKUP_DIR / filename

    backup_buffer = create_backup()

    backup_path.write_bytes(
        backup_buffer.getvalue()
    )

    return backup_path


def restore_backup(uploaded_file):

    expected_types = {
        "employees.json": dict,
        "departments.json": list,
        "attendance.json": dict,
        "leaves.json": list,
        "salaries.json": dict,
        "users.json": dict,
        "activity_log.json": list
    }

    default_data = {
        "employees.json": {},
        "departments.json": [],
        "attendance.json": {},
        "leaves.json": [],
        "salaries.json": {},
        "users.json": {},
        "activity_log.json": []
    }

    restored_data = {}
    restored_photos = {}
    photo_ids = set()
    total_photo_size = 0

    try:

        with zipfile.ZipFile(uploaded_file, "r") as backup_zip:

            filenames = backup_zip.namelist()

            if not filenames:
                raise ValueError("The backup ZIP file is empty.")

            if len(filenames) != len(set(filenames)):
                raise ValueError("The backup contains duplicate files.")

            for filename in filenames:

                info = backup_zip.getinfo(filename)

                if info.is_dir():
                    raise ValueError("Unexpected folder in backup.")

                # EMPLOYEE PHOTOGRAPHS

                if filename.startswith("employee_photos/"):

                    photo_name = filename[len("employee_photos/"):]

                    if (
                        not photo_name
                        or "/" in photo_name
                        or "\\" in photo_name
                    ):
                        raise ValueError("Invalid employee photo path.")

                    photo_path = Path(photo_name)

                    if (
                        photo_path.name != photo_name
                        or photo_path.suffix.lower()
                        not in [".jpg", ".jpeg", ".png"]
                        or not all(
                            character.isalnum() or character in "-_"
                            for character in photo_path.stem
                        )
                    ):
                        raise ValueError(
                            f"Invalid employee photo: {photo_name}"
                        )

                    if info.file_size > 10 * 1024 * 1024:
                        raise ValueError(
                            f"Employee photo {photo_name} is too large."
                        )

                    total_photo_size += info.file_size

                    if total_photo_size > 50 * 1024 * 1024:
                        raise ValueError(
                            "Total employee photo size exceeds 50 MB."
                        )

                    photo_id = photo_path.stem.lower()

                    if photo_id in photo_ids:
                        raise ValueError(
                            f"Duplicate employee photo: {photo_id}"
                        )

                    photo_ids.add(photo_id)

                    restored_photos[photo_name] = (
                        backup_zip.read(filename)
                    )

                    continue

                # JSON DATA FILES

                if filename not in BACKUP_FILES:
                    raise ValueError(
                        f"Unexpected file in backup: {filename}"
                    )

                if info.file_size > 10 * 1024 * 1024:
                    raise ValueError(
                        f"{filename} is too large to restore."
                    )

                content = json.loads(
                    backup_zip.read(filename).decode("utf-8")
                )

                if not isinstance(
                    content,
                    expected_types[filename]
                ):
                    raise ValueError(
                        f"Invalid data format in {filename}."
                    )

                restored_data[filename] = content

    except zipfile.BadZipFile:
        raise ValueError("Invalid ZIP backup file.")

    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ValueError("The backup contains invalid JSON data.")

    # Require a valid OrgSync employee file

    if "employees.json" not in restored_data:
        raise ValueError(
            "This ZIP file does not contain a valid OrgSync backup."
        )

    # Fill missing JSON files with default data

    for filename in BACKUP_FILES:

        if filename not in restored_data:
            restored_data[filename] = default_data[filename]

    # Prepare restored photographs in a temporary folder

    photo_temp_dir = BASE_DIR / "employee_photos.restore"

    if photo_temp_dir.exists():
        shutil.rmtree(photo_temp_dir)

    photo_temp_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    for photo_name, photo_content in restored_photos.items():

        photo_path = photo_temp_dir / photo_name

        photo_path.write_bytes(photo_content)

    # Prepare restored JSON files

    for filename, content in restored_data.items():

        temp_path = BASE_DIR / (filename + ".restore.tmp")

        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(content, file, indent=4)

    # Replace existing JSON files

    for filename in restored_data:

        temp_path = BASE_DIR / (filename + ".restore.tmp")
        final_path = BASE_DIR / filename

        os.replace(temp_path, final_path)

    # Replace existing employee photographs

    if EMPLOYEE_PHOTO_DIR.exists():
        shutil.rmtree(EMPLOYEE_PHOTO_DIR)

    os.replace(
        photo_temp_dir,
        EMPLOYEE_PHOTO_DIR
    )

    # Update Streamlit session data

    employee_data = restored_data["employees.json"]

    for details in employee_data.values():

        if "Dates" in details:
            details["Dates"] = tuple(details["Dates"])

    st.session_state.employee_directory = employee_data
    st.session_state.departments = restored_data["departments.json"]
    st.session_state.attendance_records = restored_data["attendance.json"]
    st.session_state.leave_records = restored_data["leaves.json"]
    st.session_state.salary_records = restored_data["salaries.json"]

    return restored_data


def log_activity(username, action, details=""):

    activity_log = load_activity_log()

    activity_log.append({
        "Username": username,
        "Action": action,
        "Details": details,
        "Timestamp": datetime.now().strftime(
            "%d-%m-%Y %I:%M:%S %p"
        )
    })

    save_activity_log(activity_log)
LOGO_PATH = BASE_DIR / "OrgSync.png"

# ==========================================
# ORGSYNC - EMPLOYEE MANAGEMENT SYSTEM
# ==========================================

FILE_NAME = "employees.json"

st.set_page_config(
    page_title="OrgSync | Employee Manager",
    page_icon=str(LOGO_PATH) if LOGO_PATH.exists() else "👥",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ==========================================
# DATA HANDLING
# ==========================================

def load_employees():

    if os.path.exists(FILE_NAME):
        try:
            with open(FILE_NAME, "r") as file:
                data = json.load(file)

            for emp_id, details in data.items():
                details["Dates"] = tuple(details["Dates"])

            return data

        except (json.JSONDecodeError, TypeError, KeyError):
            st.error("Unable to read employee records.")
            return {}

    return {}


def save_employees():

    data = {}

    for emp_id, details in employee_directory.items():
        data[emp_id] = details.copy()
        data[emp_id]["Dates"] = list(details["Dates"])

    temp_file = FILE_NAME + ".tmp"

    with open(temp_file, "w") as file:
        json.dump(data, file, indent=4)

    os.replace(temp_file, FILE_NAME)


# ==========================================
# DEPARTMENT MANAGEMENT - DATA HANDLING
# ==========================================

DEPARTMENT_FILE = BASE_DIR / "departments.json"


def load_departments():
    if DEPARTMENT_FILE.exists():
        try:
            with open(DEPARTMENT_FILE, "r") as file:
                data = json.load(file)

            return data if isinstance(data, list) else []

        except (json.JSONDecodeError, OSError):
            st.error("Unable to read department records.")
            return []

    return []


def save_departments():
    with open(DEPARTMENT_FILE, "w") as file:
        json.dump(departments, file, indent=4)


# ==========================================
# ATTENDANCE MANAGEMENT - DATA HANDLING
# ==========================================

ATTENDANCE_FILE = BASE_DIR / "attendance.json"


def load_attendance():
    if ATTENDANCE_FILE.exists():
        try:
            with open(ATTENDANCE_FILE, "r") as file:
                data = json.load(file)

            return data if isinstance(data, dict) else {}

        except (json.JSONDecodeError, OSError):
            st.error("Unable to read attendance records.")
            return {}

    return {}


def save_attendance():
    with open(ATTENDANCE_FILE, "w") as file:
        json.dump(attendance_records, file, indent=4)

# ==========================================
# LEAVE MANAGEMENT - DATA HANDLING
# ==========================================

LEAVE_FILE = BASE_DIR / "leaves.json"

SALARY_FILE = BASE_DIR / "salaries.json"


def load_salaries():
    if SALARY_FILE.exists():
        try:
            with open(SALARY_FILE, "r") as file:
                data = json.load(file)
            return data if isinstance(data, dict) else {}
        except (json.JSONDecodeError, OSError):
            st.error("Unable to read salary records.")
            return {}
    return {}


def save_salaries():
    records = st.session_state.get("salary_records", {})

    valid_employee_ids = set(
        st.session_state.employee_directory.keys()
    )

    cleaned_records = {
        emp_id: monthly_records
        for emp_id, monthly_records in records.items()
        if emp_id in valid_employee_ids
    }

    st.session_state.salary_records = cleaned_records

    with open(SALARY_FILE, "w") as file:
        json.dump(cleaned_records, file, indent=4)
    
def load_leaves():
    if LEAVE_FILE.exists():
        try:
            with open(LEAVE_FILE, "r") as file:
                data = json.load(file)

            return data if isinstance(data, list) else []

        except (json.JSONDecodeError, OSError):
            st.error("Unable to read leave records.")
            return []

    return []


def save_leaves():
    with open(LEAVE_FILE, "w") as file:
        json.dump(leave_records, file, indent=4)

# ==========================================
# PDF EMPLOYEE REPORT GENERATOR
# ==========================================


def generate_employee_pdf(employee_data):

    buffer = BytesIO()

    pdf = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=25,
        leftMargin=25,
        topMargin=30,
        bottomMargin=30
    )

    styles = getSampleStyleSheet()
    elements = []

    elements.append(
        Paragraph("OrgSync - Employee Report", styles["Title"])
    )

    elements.append(Spacer(1, 15))

    total_employees = len(employee_data)

    total_salary = sum(
        get_latest_salary(emp_id)
        for emp_id, _ in employee_data
    )

    elements.append(
        Paragraph(
            f"Total Employees: {total_employees}",
            styles["Normal"]
        )
    )

    elements.append(
        Paragraph(
            f"Total Monthly Salary: Rs. {total_salary:,.2f}",
            styles["Normal"]
        )
    )

    elements.append(Spacer(1, 20))

    data = [[
        "Photo",
        "Employee ID",
        "Name",
        "Department",
        "Gender",
        "Salary",
        "Date of Birth",
        "Joining Date"
    ]]

    for emp_id, details in employee_data:

        dates = details.get(
            "Dates",
            ("Not specified", "Not specified")
        )

        # Retrieve saved employee photograph
        photo_path = get_employee_photo_path(emp_id)

        if photo_path and photo_path.exists():

            try:
                photo = PDFImage(
                    str(photo_path),
                    width=38,
                    height=38,
                    kind="proportional"
                )

            except Exception:
                photo = "No Photo"

        else:
            photo = "No Photo"

        data.append([
            photo,
            str(emp_id),
            str(details.get("Name", "")),
            str(details.get("Department", "")),
            str(details.get("Gender", "Not specified")),
            f"Rs. {details.get('Salary', 0):,.2f}",
            str(dates[0]),
            str(dates[1])
        ])

    table = Table(
        data,
        repeatRows=1,
        colWidths=[55, 65, 100, 90, 65, 85, 85, 85]
    )

    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#172B4D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#EAF0F8")]),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))

    elements.append(table)

    pdf.build(elements)

    buffer.seek(0)

    return buffer
def generate_employee_qr(emp_id):

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=8,
        border=3
    )

    # Store only the Employee ID in the QR code
    qr.add_data(f"OrgSync Employee ID: {emp_id}")

    qr.make(fit=True)

    qr_image = qr.make_image(
        fill_color="black",
        back_color="white"
    )

    qr_buffer = BytesIO()

    qr_image.save(
        qr_buffer,
        format="PNG"
    )

    qr_buffer.seek(0)

    return qr_buffer

def generate_employee_id_card(emp_id, details, photo_bytes=None):

    buffer = BytesIO()

    card_width = 243
    card_height = 153

    pdf = canvas.Canvas(
        buffer,
        pagesize=(card_width, card_height)
    )

    # CARD BACKGROUND AND BORDER

    pdf.setFillColor(colors.white)
    pdf.roundRect(
        2, 2,
        card_width - 4,
        card_height - 4,
        10,
        fill=1,
        stroke=0
    )

    pdf.setStrokeColor(colors.HexColor("#CBD5E1"))
    pdf.setLineWidth(0.8)
    pdf.roundRect(
        2, 2,
        card_width - 4,
        card_height - 4,
        10,
        fill=0,
        stroke=1
    )

    # PROFESSIONAL HEADER

    pdf.setFillColor(colors.HexColor("#172B4D"))
    pdf.roundRect(
        3, 108,
        card_width - 6,
        42,
        8,
        fill=1,
        stroke=0
    )

    # ORGSYNC LOGO

    if LOGO_PATH.exists():
        pdf.drawImage(
            ImageReader(str(LOGO_PATH)),
            12, 114,
            width=30,
            height=30,
            preserveAspectRatio=True,
            mask="auto"
        )

    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 15)
    pdf.drawString(48, 132, "OrgSync")

    pdf.setFont("Helvetica", 6.5)
    pdf.drawString(48, 120, "EMPLOYEE IDENTIFICATION CARD")

    # QR CODE

    qr_buffer = generate_employee_qr(emp_id)

    pdf.drawImage(
        ImageReader(qr_buffer),
        196, 113,
        width=33,
        height=33,
        preserveAspectRatio=True,
        mask="auto"
    )

    # EMPLOYEE PHOTO

    photo_x = 14
    photo_y = 32
    photo_width = 64
    photo_height = 69

    pdf.setFillColor(colors.HexColor("#EAF0F8"))
    pdf.roundRect(
        photo_x, photo_y,
        photo_width, photo_height,
        5,
        fill=1,
        stroke=0
    )

    if photo_bytes:
        try:
            pdf.drawImage(
                ImageReader(BytesIO(photo_bytes)),
                photo_x + 2,
                photo_y + 2,
                width=photo_width - 4,
                height=photo_height - 4,
                preserveAspectRatio=True,
                anchor="c",
                mask="auto"
            )

        except Exception:
            pdf.setFillColor(colors.HexColor("#64748B"))
            pdf.setFont("Helvetica", 8)
            pdf.drawCentredString(
                photo_x + photo_width / 2,
                photo_y + photo_height / 2,
                "PHOTO"
            )
    else:
        pdf.setFillColor(colors.HexColor("#64748B"))
        pdf.setFont("Helvetica", 8)
        pdf.drawCentredString(
            photo_x + photo_width / 2,
            photo_y + photo_height / 2,
            "PHOTO"
        )

    # EMPLOYEE DETAILS

    x = 89
    y = 99

    professional = details.get("Professional", {})

    if not isinstance(professional, dict):
        professional = {}

    designation = professional.get(
        "Job Title", "Not specified"
    )

    approval = details.get("ID Card Approval", {})

    if not isinstance(approval, dict):
        approval = {}

    is_approved = approval.get("approved", False)

    employee_name = str(
        details.get("Name", "Employee")
    )[:24]

    pdf.setFillColor(colors.HexColor("#172B4D"))
    pdf.setFont("Helvetica-Bold", 9.5)
    pdf.drawString(x, y, employee_name)

    pdf.setFillColor(colors.HexColor("#64748B"))
    pdf.setFont("Helvetica", 5.5)
    pdf.drawString(x, y - 9, "EMPLOYEE INFORMATION")

    pdf.setFillColor(colors.HexColor("#475569"))
    pdf.setFont("Helvetica", 6.5)

    y -= 21
    pdf.drawString(
        x, y,
        f"Employee ID: {str(emp_id)[:22]}"
    )

    y -= 10
    pdf.drawString(
        x, y,
        f"Department: {str(details.get('Department', 'Not specified'))[:22]}"
    )

    y -= 10
    pdf.drawString(
        x, y,
        f"Designation: {str(designation)[:22]}"
    )

    dates = details.get("Dates", ("", ""))

    try:
        joining_date = dates[1]
    except (IndexError, TypeError):
        joining_date = "Not specified"

    y -= 10
    pdf.drawString(
        x, y,
        f"Joining Date: {str(joining_date)[:18]}"
    )

    # HR CHIEF APPROVAL PANEL

    panel_x = 89
    panel_y = 12
    panel_width = 142
    panel_height = 27

    if is_approved:

        pdf.setFillColor(colors.HexColor("#F0FDF4"))
        pdf.setStrokeColor(colors.HexColor("#86EFAC"))

    else:

        pdf.setFillColor(colors.HexColor("#FFFBEB"))
        pdf.setStrokeColor(colors.HexColor("#FCD34D"))

    pdf.roundRect(
        panel_x,
        panel_y,
        panel_width,
        panel_height,
        5,
        fill=1,
        stroke=1
    )

    if is_approved:

        pdf.setFillColor(colors.HexColor("#15803D"))
        pdf.setFont("Helvetica-Bold", 6.5)
        pdf.drawString(
            panel_x + 7,
            panel_y + 19,
            "HR APPROVED"
        )

        pdf.setFillColor(colors.HexColor("#172B4D"))
        pdf.setFont("Helvetica-Bold", 7)
        pdf.drawString(
            panel_x + 7,
            panel_y + 10,
            "Dr. Deb Bajaj"
        )

        pdf.setFillColor(colors.HexColor("#475569"))
        pdf.setFont("Helvetica", 5.5)
        pdf.drawString(
            panel_x + 7,
            panel_y + 3,
            f"HR Chief | {str(approval.get('approved_at', ''))[:20]}"
        )

    else:

        pdf.setFillColor(colors.HexColor("#B45309"))
        pdf.setFont("Helvetica-Bold", 6.5)
        pdf.drawString(
            panel_x + 7,
            panel_y + 17,
            "PENDING HR APPROVAL"
        )

        pdf.setFillColor(colors.HexColor("#64748B"))
        pdf.setFont("Helvetica", 5.5)
        pdf.drawString(
            panel_x + 7,
            panel_y + 7,
            "Awaiting HR Chief authorization"
        )

    # FINISH PDF

    pdf.save()

    buffer.seek(0)

    return buffer

def get_employee_photo_path(emp_id):

    safe_emp_id = "".join(
        character
        for character in str(emp_id)
        if character.isalnum() or character in "-_"
    )

    for extension in [".jpg", ".jpeg", ".png"]:

        photo_path = (
            EMPLOYEE_PHOTO_DIR / f"{safe_emp_id}{extension}"
        )

        if photo_path.exists():
            return photo_path

    return None


def save_employee_photo(emp_id, uploaded_photo):

    if uploaded_photo is None:
        return None

    extension = Path(uploaded_photo.name).suffix.lower()

    if extension not in [".jpg", ".jpeg", ".png"]:
        raise ValueError("Only JPG, JPEG and PNG photos are allowed.")

    EMPLOYEE_PHOTO_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    safe_emp_id = "".join(
        character
        for character in str(emp_id)
        if character.isalnum() or character in "-_"
    )

    photo_path = (
        EMPLOYEE_PHOTO_DIR / f"{safe_emp_id}{extension}"
    )

    # Remove an older photograph with a different extension
    for old_photo in EMPLOYEE_PHOTO_DIR.glob(
        f"{safe_emp_id}.*"
    ):

        if old_photo != photo_path:
            old_photo.unlink()

    photo_path.write_bytes(
        uploaded_photo.getvalue()
    )

    return photo_path


def load_employee_photo(emp_id):

    photo_path = get_employee_photo_path(emp_id)

    if photo_path is not None:
        return photo_path.read_bytes()

    return None


# ==========================================
# SESSION STATE
# ==========================================

if "employee_directory" not in st.session_state:
    st.session_state.employee_directory = load_employees()

if "theme" not in st.session_state:
    st.session_state.theme = "Light"

employee_directory = st.session_state.employee_directory

# Load saved departments
if "departments" not in st.session_state:
    st.session_state.departments = load_departments()

departments = st.session_state.departments

# Load attendance records
if "attendance_records" not in st.session_state:
    st.session_state.attendance_records = load_attendance()

attendance_records = st.session_state.attendance_records

# Load leave records
if "leave_records" not in st.session_state:
    st.session_state.leave_records = load_leaves()

leave_records = st.session_state.leave_records

if "salary_records" not in st.session_state:
    st.session_state.salary_records = load_salaries()

salary_records = st.session_state.salary_records
# Remove salary records belonging to deleted employees
valid_employee_ids = set(employee_directory.keys())

salary_records = {
    emp_id: monthly_records
    for emp_id, monthly_records in salary_records.items()
    if emp_id in valid_employee_ids
}

st.session_state.salary_records = salary_records
save_salaries()

def get_latest_salary(emp_id):

    monthly_records = salary_records.get(emp_id, {})

    if not monthly_records:
        return float(
            employee_directory.get(emp_id, {}).get("Salary", 0)
        )

    latest_month = max(monthly_records.keys())

    return float(
        monthly_records[latest_month].get("Net Salary", 0) or 0
    )

# Import existing department names
for details in employee_directory.values():

    old_department = details.get("Department", "").strip()

    if old_department and not any(
        dept.lower() == old_department.lower()
        for dept in departments
    ):
        departments.append(old_department)

save_departments()


# ==========================================
# VALIDATION
# ==========================================

def valid_name(value):
    return bool(value.strip())


def valid_date(value):
    try:
        datetime.strptime(value, "%d-%m-%Y")
        return True
    except ValueError:
        return False


# ==========================================
# AUTOMATIC EMPLOYEE ID GENERATOR
# ==========================================

def generate_employee_id():

    highest_id = 100

    for emp_id in employee_directory.keys():

        emp_id = str(emp_id).upper()

        # Supports IDs like EMP101, EMP102
        if emp_id.startswith("EMP") and emp_id[3:].isdigit():

            number = int(emp_id[3:])
            highest_id = max(highest_id, number)

        # Also supports existing numeric IDs like 101, 102
        elif emp_id.isdigit():

            number = int(emp_id)
            highest_id = max(highest_id, number)

    return f"EMP{highest_id + 1}"


# ==========================================
# SIDEBAR
# ==========================================

if LOGO_PATH.exists():
    st.sidebar.image(
        str(LOGO_PATH),
        use_container_width=True
    )
else:
    st.sidebar.error(
        "Logo not found. Place orgsync.png beside app.py."
    )

st.sidebar.divider()

st.sidebar.markdown("### Appearance")

theme = st.sidebar.selectbox(
    "Choose Theme",
    ["Light", "Dark"],
    key="theme"
)

st.sidebar.divider()

st.sidebar.markdown("### Navigation")

# =====================================================
# AUTHENTICATION SYSTEM
# =====================================================

if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if "username" not in st.session_state:
    st.session_state.username = ""

if "captcha" not in st.session_state:
    st.session_state.captcha = generate_captcha()

if "login_attempts" not in st.session_state:
    st.session_state.login_attempts = 0

if "login_lockout_until" not in st.session_state:
    st.session_state.login_lockout_until = 0

# SESSION TIMEOUT CHECK

if st.session_state.logged_in:

    last_activity = st.session_state.get(
        "last_activity",
        time.time()
    )

    if time.time() - last_activity >= 1800:

        expired_username = st.session_state.username

        log_activity(
            expired_username,
            "Session Timeout",
            "Administrator automatically logged out after 30 minutes of inactivity"
        )

        st.session_state.logged_in = False
        st.session_state.username = ""
        st.session_state.last_activity = 0

        st.session_state.auth_message = (
            "Your session expired due to inactivity. Please log in again."
        )

        st.rerun()

    else:

        st.session_state.last_activity = time.time()
        
users = load_users()

# CHECK ACCOUNT STATUS DURING EVERY SESSION RERUN

if st.session_state.logged_in:

    current_username = st.session_state.username
    current_user = users.get(current_username)

    if (
        current_user is None
        or (
            isinstance(current_user, dict)
            and not current_user.get("active", True)
        )
    ):

        st.session_state.logged_in = False
        st.session_state.username = ""
        st.session_state.user_role = ""
        st.session_state.employee_id = None
        st.session_state.last_activity = 0

        st.session_state.auth_message = (
            "Your account is deactivated or unavailable. "
            "Please contact an administrator."
        )

        st.rerun()

if not st.session_state.logged_in:

    st.markdown(
        '<div class="main-title">🔐 Welcome to OrgSync</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">Please log in to continue.</div>',
        unsafe_allow_html=True
    )

    if st.session_state.get("auth_message"):
        st.error(st.session_state.auth_message)
        st.session_state.auth_message = ""

    # ADMIN REGISTRATION
    if not users:

        st.subheader("👤 Create Administrator Account")

        new_username = st.text_input(
            "Admin Username",
            key="admin_username"
        )

        new_password = st.text_input(
            "Password",
            type="password",
            key="admin_password"
        )

        confirm_password = st.text_input(
            "Confirm Password",
            type="password",
            key="admin_confirm_password"
        )

        st.write("Enter the CAPTCHA shown below:")
        st.code(st.session_state.captcha)

        if st.button(
            "🔄 Refresh CAPTCHA",
            key="refresh_register_captcha"
        ):
            st.session_state.captcha = generate_captcha()
            st.rerun()

        captcha_input = st.text_input(
            "CAPTCHA Verification",
            placeholder="Enter the 6-character code",
            key="admin_captcha"
        )

        if st.button(
            "Create Admin Account",
            use_container_width=True,
            key="register_admin"
        ):

            if not new_username.strip():
                st.error("Please enter a username.")

            elif len(new_password) < 8:
                st.error("Password must contain at least 8 characters.")

            elif new_password != confirm_password:
                st.error("Passwords do not match.")

            elif captcha_input.strip().upper() != st.session_state.captcha:

                st.session_state.auth_message = (
                    "Incorrect CAPTCHA. A new CAPTCHA has been generated."
                )
                st.session_state.captcha = generate_captcha()
                st.rerun()

            else:

                users[new_username.strip()] = {
                    "password": hash_password(new_password),
                    "role": "Admin"
                }

                save_users(users)

                log_activity(
                    new_username.strip(),
                    "Account Registration",
                    "Administrator account created"
                )
                st.success("Administrator account created!")
                st.rerun()

    # ADMIN LOGIN
    else:
        lockout_remaining = max(
            0,
            int(
                st.session_state.login_lockout_until - time.time()
            )
        )

        if (
            lockout_remaining == 0
            and st.session_state.login_lockout_until != 0
        ):
            st.session_state.login_lockout_until = 0
            st.session_state.login_attempts = 0

        if lockout_remaining > 0:

            minutes = lockout_remaining // 60
            seconds = lockout_remaining % 60

            st.error(
                f"Login temporarily locked. Try again in "
                f"{minutes} minute(s) and {seconds} second(s)."
            )
        st.subheader("🔑 Admin Login")

        username = st.text_input(
            "Username",
            key="login_username"
        )

        password = st.text_input(
            "Password",
            type="password",
            key="login_password"
        )

        st.write("Enter the CAPTCHA shown below:")
        st.code(st.session_state.captcha)

        if st.button(
            "🔄 Refresh CAPTCHA",
            key="refresh_login_captcha"
        ):
            st.session_state.captcha = generate_captcha()
            st.rerun()

        captcha_input = st.text_input(
            "CAPTCHA Verification",
            placeholder="Enter the 6-character code",
            key="login_captcha"
        )

        if st.button(
            "Login",
            use_container_width=True,
            key="admin_login",
            disabled=lockout_remaining > 0
        ):

            if (
                captcha_input.strip().upper() == st.session_state.captcha
                and username in users
                and (
                    not isinstance(users[username], dict)
                    or users[username].get("active", True)
                )
                and verify_password(
                    password,
                    users[username]["password"]
                    if isinstance(users[username], dict)
                    else users[username]
                )
            ):

                st.session_state.logged_in = True
                st.session_state.username = username

                st.session_state.user_role = (
                    users[username].get("role", "Admin")
                    if isinstance(users[username], dict)
                    else "Admin"
                )

                # Store the linked Employee ID
                st.session_state.employee_id = (
                    users[username].get("employee_id")
                    if isinstance(users[username], dict)
                    else None
                )

                st.session_state.login_attempts = 0
                st.session_state.login_lockout_until = 0
                st.session_state.last_activity = time.time()

                log_activity(
                    username,
                    "Login",
                    "Administrator logged in"
                )

                st.rerun()

            else:

                st.session_state.login_attempts += 1

                log_activity(
                    username if username else "Unknown",
                    "Failed Login Attempt",
                    f"Failed login attempt "
                    f"{st.session_state.login_attempts} of 5"
                )
                if st.session_state.login_attempts >= 5:

                    st.session_state.login_lockout_until = time.time() + 300

                    log_activity(
                        username if username else "Unknown",
                        "Login Locked",
                        "Five failed login attempts. Login locked for 5 minutes."
                    )

                    st.session_state.auth_message = (
                        "Too many failed attempts. Login is locked for 5 minutes."
                    )

                else:

                    remaining_attempts = (
                        5 - st.session_state.login_attempts
                    )

                    st.session_state.auth_message = (
                        f"Invalid username, password or CAPTCHA. "
                        f"{remaining_attempts} attempt(s) remaining."
                    )

                st.session_state.captcha = generate_captcha()
                st.rerun()

    st.stop()


# ==========================================
# ORGANIZED SIDEBAR NAVIGATION
# ==========================================

def update_navigation(selected_key):

    selected_page = st.session_state[selected_key]

    if selected_page:
        st.session_state.active_menu = selected_page

    navigation_keys = [
        "nav_overview",
        "nav_employee",
        "nav_attendance",
        "nav_payroll",
        "nav_reports",
        "nav_insights",
        "nav_admin"
    ]

    for key in navigation_keys:
        if key != selected_key:
            st.session_state[key] = None


# Set default page
if "active_menu" not in st.session_state:
    st.session_state.active_menu = "🏠 Dashboard"

# Initialize radio button states
navigation_defaults = {
    "nav_overview": "🏠 Dashboard",
    "nav_employee": None,
    "nav_attendance": None,
    "nav_payroll": None,
    "nav_reports": None,
    "nav_insights": None,
    "nav_admin": None
}

for key, value in navigation_defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# ==========================================
# ROLE-BASED PAGE ACCESS CONTROL
# ==========================================

user_role = st.session_state.get("user_role", "Admin")


ROLE_PERMISSIONS = {

    "Admin": {
        "ALL"
    },

    "HR": {
        "🏠 Dashboard",
        "👤 My Profile",
        "📅 My Attendance",
        "📝 My Leave",
        "💰 My Salary",
        "📁 My Documents",

        "➕ Add Employee",
        "📋 Employee Directory",
        "🔍 Search Employee",
        "✏️ Update Employee",
        "🗑️ Delete Employee",
        "🪪 Employee ID Cards",
        "📄 PDF Reports",
        "📊 Excel Export",
        "📤 Import Employees",
        "🏢 Department Management",
        "📅 Employee Attendance",
        "📝 Leave Management",
        "💰 Salary Management",
        "🎉 Birthday & Anniversary"
    },

    "Manager": {
        "🏠 Dashboard",
        "👤 My Profile",
        "📅 My Attendance",
        "📝 My Leave",
        "💰 My Salary",
        "📁 My Documents",

        "📋 Employee Directory",
        "🔍 Search Employee",
        "🪪 Employee ID Cards",
        "📅 Employee Attendance",
        "📝 Leave Management"
    },

    "Employee": {
        "🏠 Dashboard",
        "👤 My Profile",
        "📅 My Attendance",
        "📝 My Leave",
        "💰 My Salary",
        "📁 My Documents"
    }
}

allowed_pages = ROLE_PERMISSIONS.get(user_role, set())


# ==========================================
# FILTER SIDEBAR OPTIONS BY USER ROLE
# ==========================================

def get_allowed_navigation(pages):

    if "ALL" in allowed_pages:
        return pages

    return [
        page for page in pages
        if page in allowed_pages
    ]

# 1. Overview
with st.sidebar.expander("🏠 Overview", expanded=True):

    st.radio(
        "Overview",
        get_allowed_navigation(["🏠 Dashboard"]),
        key="nav_overview",
        index=None,
        on_change=update_navigation,
        args=("nav_overview",),
        label_visibility="collapsed"
    )


with st.sidebar.expander("👤 Employee Self-Service", expanded=True):

    st.radio(
        "Employee Self-Service",
        get_allowed_navigation([
            "👤 My Profile",
            "📅 My Attendance",
            "📝 My Leave",
            "💰 My Salary",
            "📁 My Documents"
        ]),
        key="nav_employee_self_service",
        index=None,
        on_change=update_navigation,
        args=("nav_employee_self_service",),
        label_visibility="collapsed"
    )

# 2. Employee Management

employee_navigation = get_allowed_navigation([
    "➕ Add Employee",
    "📋 Employee Directory",
    "🔍 Search Employee",
    "✏️ Update Employee",
    "🗑️ Delete Employee",
    "🪪 Employee ID Cards"
])

if employee_navigation:

    with st.sidebar.expander("👥 Employee Management"):

        st.radio(
            "Employee Management",
            employee_navigation,
            key="nav_employee",
            index=None,
            on_change=update_navigation,
            args=("nav_employee",),
            label_visibility="collapsed"
        )


# 3. Attendance & Leave

attendance_navigation = get_allowed_navigation([
    "📷 QR Code Scanner",
    "📲 QR Attendance",
    "📅 Employee Attendance",
    "📝 Leave Management"
])

if attendance_navigation:

    with st.sidebar.expander("📅 Attendance & Leave"):

        st.radio(
            "Attendance & Leave",
            attendance_navigation,
            key="nav_attendance",
            index=None,
            on_change=update_navigation,
            args=("nav_attendance",),
            label_visibility="collapsed"
        )


# 4. Departments & Payroll

payroll_navigation = get_allowed_navigation([
    "🏢 Department Management",
    "💰 Salary Management"
])

if payroll_navigation:

    with st.sidebar.expander("🏢 Departments & Payroll"):

        st.radio(
            "Departments & Payroll",
            payroll_navigation,
            key="nav_payroll",
            index=None,
            on_change=update_navigation,
            args=("nav_payroll",),
            label_visibility="collapsed"
        )


# 5. Reports & Data

reports_navigation = get_allowed_navigation([
    "📄 PDF Reports",
    "📊 Excel Export",
    "📤 Import Employees",
    "💾 Backup & Restore"
])

if reports_navigation:

    with st.sidebar.expander("📁 Reports & Data"):

        st.radio(
            "Reports & Data",
            reports_navigation,
            key="nav_reports",
            index=None,
            on_change=update_navigation,
            args=("nav_reports",),
            label_visibility="collapsed"
        )


# 6. Insights & Activity

insights_navigation = get_allowed_navigation([
    "📈 Analytics Dashboard",
    "🎉 Birthday & Anniversary",
    "🕒 Activity Log"
])

if insights_navigation:

    with st.sidebar.expander("📊 Insights & Activity"):

        st.radio(
            "Insights & Activity",
            insights_navigation,
            key="nav_insights",
            index=None,
            on_change=update_navigation,
            args=("nav_insights",),
            label_visibility="collapsed"
        )


# 7. Administration

admin_navigation = get_allowed_navigation([
    "🔐 Change Admin Password",
    "👥 Admin Account Management",
    "👥 User Management"
])

if admin_navigation:

    with st.sidebar.expander("🔐 Administration"):

        st.radio(
            "Administration",
            admin_navigation,
            key="nav_admin",
            index=None,
            on_change=update_navigation,
            args=("nav_admin",),
            label_visibility="collapsed"
        )


# Selected page used by the existing application
menu = st.session_state.active_menu


# ==========================================
# ROLE-BASED PAGE ACCESS CONTROL
# ==========================================

user_role = st.session_state.get("user_role", "Admin")

ROLE_PERMISSIONS = {

    "Admin": {
        "ALL"
    },

    "HR": {
        "🏠 Dashboard",
        "➕ Add Employee",
        "📋 Employee Directory",
        "🔍 Search Employee",
        "✏️ Update Employee",
        "🗑️ Delete Employee",
        "🪪 Employee ID Cards",
        "📄 PDF Reports",
        "📊 Excel Export",
        "📤 Import Employees",
        "🏢 Department Management",
        "📅 Employee Attendance",
        "📝 Leave Management",
        "💰 Salary Management",
        "🎉 Birthday & Anniversary"
    },

    "Manager": {
        "🏠 Dashboard",
        "📋 Employee Directory",
        "🔍 Search Employee",
        "🪪 Employee ID Cards",
        "📅 Employee Attendance",
        "📝 Leave Management"
    },

    "Employee": {
        "🏠 Dashboard",
        "👤 My Profile"
    }
}

allowed_pages = ROLE_PERMISSIONS.get(user_role, set())

if "ALL" not in allowed_pages and menu not in allowed_pages:

    st.warning(
        f"Access denied! Your assigned role ({user_role}) "
        "does not have permission to access this page."
    )

    menu = "🏠 Dashboard"
    st.session_state.active_menu = menu

st.sidebar.divider()

st.sidebar.markdown(
    f"👤 **Logged in as:** {st.session_state.username}"
)

if "confirm_logout" not in st.session_state:
    st.session_state.confirm_logout = False

if st.sidebar.button(
    "🚪 Logout",
    use_container_width=True
):
    st.session_state.confirm_logout = True
    st.rerun()

if st.session_state.confirm_logout:

    st.sidebar.warning("Are you sure you want to logout?")

    col1, col2 = st.sidebar.columns(2)

    with col1:

        if st.button("Yes, Logout", key="confirm_logout_button"):

            current_username = st.session_state.username

            log_activity(
                current_username,
                "Logout",
                "Administrator logged out"
            )

            st.session_state.logged_in = False
            st.session_state.username = ""
            st.session_state.confirm_logout = False
            st.session_state.last_activity = 0
            st.session_state.captcha = generate_captcha()

            st.rerun()

    with col2:

        if st.button("Cancel", key="cancel_logout_button"):

            st.session_state.confirm_logout = False
            st.rerun()

st.sidebar.divider()

st.sidebar.markdown(
    """
    <div class="sidebar-card">
        <div class="sidebar-brand">OrgSync</div>
        <div class="sidebar-description">
            Employee Management System
        </div>
        <div class="sidebar-version">Version 1.0</div>
    </div>
    """,
    unsafe_allow_html=True
)


# ==========================================
# CUSTOM STYLING
# ==========================================

if theme == "Light":

    background = "#f5f8ff"
    sidebar_bg = "#ffffff"
    card_bg = "#ffffff"
    text_color = "#172b4d"
    muted_color = "#64748b"
    border_color = "#e2eaf5"
    accent = "#2563eb"
    metric_bg = "linear-gradient(135deg, #ffffff, #edf4ff)"
    shadow = "0 4px 15px rgba(30, 64, 175, 0.06)"

else:

    background = "#101827"
    sidebar_bg = "#172337"
    card_bg = "#1c2a40"
    text_color = "#e5edf9"
    muted_color = "#a7b6ca"
    border_color = "#30435e"
    accent = "#60a5fa"
    metric_bg = "linear-gradient(135deg, #1c2a40, #223653)"
    shadow = "0 4px 15px rgba(0, 0, 0, 0.18)"


st.markdown(
    f"""
    <style>

    .stApp {{
        background-color: {background};
        color: {text_color};
    }}

    [data-testid="stSidebar"] {{
        background-color: {sidebar_bg};
        border-right: 1px solid {border_color};
    }}

    [data-testid="stSidebar"] * {{
        color: {text_color};
    }}


/* Modern Sidebar Navigation */

[data-testid="stSidebar"] [data-testid="stExpander"] {{
    border: 1px solid {border_color};
    border-radius: 12px;
    margin-bottom: 10px;
    background: {card_bg};
}}

[data-testid="stSidebar"] [data-testid="stExpander"] details summary {{
    font-weight: 700;
    padding: 12px;
}}

[data-testid="stSidebar"] [role="radiogroup"] {{
    gap: 5px;
    padding: 4px 8px 10px 8px;
}}

[data-testid="stSidebar"] [role="radiogroup"] label {{
    border-radius: 8px;
    padding: 7px 10px;
    margin-bottom: 2px;
    transition: all 0.2s ease;
}}

[data-testid="stSidebar"] [role="radiogroup"] label:hover {{
    background: {metric_bg};
}}

[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {{
    background: {metric_bg};
    border-left: 3px solid {accent};
    font-weight: 700;
}}

[data-testid="stSidebar"] [role="radiogroup"] label p {{
    font-size: 13px;
    font-weight: 500;
}}

    .block-container {{
        padding-top: 2rem;
        padding-bottom: 2rem;
    }}

    h1, h2, h3, h4, p, label {{
        color: {text_color};
    }}

    .main-title {{
        font-size: 34px;
        font-weight: 800;
        color: {accent};
        margin-bottom: 4px;
    }}

    .subtitle {{
        font-size: 15px;
        color: {muted_color};
        margin-bottom: 24px;
    }}

    .section-title {{
        font-size: 22px;
        font-weight: 700;
        color: {text_color};
        margin-top: 10px;
        margin-bottom: 16px;
    }}

    [data-testid="stMetric"] {{
        background: {metric_bg};
        border: 1px solid {border_color};
        border-radius: 16px;
        padding: 22px;
        box-shadow: {shadow};
        transition: 0.2s ease;
    }}

    [data-testid="stMetricLabel"] {{
        color: {muted_color} !important;
        font-weight: 600;
    }}

    [data-testid="stMetricValue"] {{
        color: {accent} !important;
        font-size: 30px;
        font-weight: 800;
    }}

    .sidebar-card {{
        background: {metric_bg};
        border: 1px solid {border_color};
        padding: 18px;
        border-radius: 14px;
        margin-top: 12px;
    }}

    .sidebar-brand {{
        color: {accent};
        font-size: 21px;
        font-weight: 800;
    }}

    .sidebar-description {{
        color: {muted_color};
        font-size: 13px;
        margin-top: 5px;
    }}

    .sidebar-version {{
        color: {muted_color};
        font-size: 11px;
        margin-top: 12px;
    }}

    div.stButton > button {{
        border-radius: 10px;
        font-weight: 600;
        min-height: 42px;
        transition: 0.2s ease;
    }}

    div.stButton > button:hover {{
        border-color: {accent};
        color: {accent};
    }}

    div[data-testid="stForm"] {{
        background-color: {card_bg};
        border: 1px solid {border_color};
        border-radius: 16px;
        padding: 24px;
        box-shadow: {shadow};
    }}

    [data-testid="stDataFrame"] {{
        border: 1px solid {border_color};
        border-radius: 12px;
        overflow: hidden;
    }}

    [data-testid="stTextInput"] input,
    [data-testid="stNumberInput"] input {{
        border-radius: 9px;
    }}

    [data-testid="stSelectbox"] > div > div {{
        border-radius: 9px;
    }}

    .footer {{
        text-align: center;
        color: {muted_color};
        padding: 24px 10px;
        font-size: 13px;
        border-top: 1px solid {border_color};
        margin-top: 35px;
    }}

    </style>
    """,
    unsafe_allow_html=True
)


# ==========================================
# DASHBOARD
# ==========================================


# ==========================================
# DASHBOARD
# ==========================================

if menu == "🏠 Dashboard":

    user_role = st.session_state.get("user_role", "User")
    username = st.session_state.get("username", "User")

    if user_role == "Employee":
        employee_id = st.session_state.get("employee_id")
        employee = employee_directory.get(employee_id, {})
        display_name = employee.get("Name", username)
    else:
        display_name = username

    st.markdown(
        f"""
        <h2 style="color:#2563eb;">
            Hi, {display_name}! 👋
        </h2>
        <p style="color:gray;">
            Welcome to OrgSync | {user_role} Dashboard
        </p>
        """,
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="main-title">Welcome to OrgSync</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">'
        'Your centralized employee management dashboard'
        '</div>',
        unsafe_allow_html=True
    )

    st.divider()

    # DASHBOARD METRICS

    total = len(employee_directory)

    department_names = set(
        emp.get("Department", "Not specified")
        for emp in employee_directory.values()
    )

    total_salary = sum(
        get_latest_salary(emp_id)
        for emp_id in employee_directory
    )

    col1, col2, col3 = st.columns(3)

    col1.metric("👥 Total Employees", total)

    col2.metric("🏢 Departments", len(department_names))

    col3.metric("💰 Total Salary", f"₹{total_salary:,.2f}")

    st.divider()

    # RECENT EMPLOYEE RECORDS

    st.markdown(
        '<div class="section-title">📋 Recent Employee Records</div>',
        unsafe_allow_html=True
    )

    if employee_directory:

        records = []

        for emp_id, details in employee_directory.items():

            dates = details.get("Dates", ("", ""))

            records.append({
                "Employee ID": emp_id,
                "Name": details.get("Name", ""),
                "Department": details.get("Department", ""),
                "Gender": details.get("Gender", "Not specified"),
                "Salary": f"₹{details.get('Salary', 0):,.2f}",
                "Date of Birth": dates[0] if len(dates) > 0 else "",
                "Joining Date": dates[1] if len(dates) > 1 else ""
            })

        st.dataframe(
            records[-5:][::-1],
            use_container_width=True,
            hide_index=True
        )

    else:
        st.info("No employee records available yet.")

    st.divider()

    # DEPARTMENT OVERVIEW

    st.markdown(
        '<div class="section-title">📊 Department Overview</div>',
        unsafe_allow_html=True
    )

    if employee_directory:

        department_counts = {}

        for emp in employee_directory.values():

            dept = emp.get("Department", "Not specified")

            department_counts[dept] = (
                department_counts.get(dept, 0) + 1
            )

        department_df = pd.DataFrame(
            list(department_counts.items()),
            columns=["Department", "Employees"]
        )

        fig = px.pie(
            department_df,
            names="Department",
            values="Employees",
            hole=0.45,
            title="Employee Distribution by Department"
        )

        st.plotly_chart(fig, use_container_width=True)

        st.divider()

        # SALARY OVERVIEW

        st.markdown(
            '<div class="section-title">'
            '💼 Salary Overview by Department'
            '</div>',
            unsafe_allow_html=True
        )

        salary_by_department = {}

        for emp_id, emp in employee_directory.items():

            dept = emp.get("Department", "Not specified")

            latest_salary = get_latest_salary(emp_id)

            salary_by_department[dept] = (
                salary_by_department.get(dept, 0)
                + latest_salary
            )

        salary_df = pd.DataFrame(
            list(salary_by_department.items()),
            columns=["Department", "Total Salary"]
        )

        fig = px.bar(
            salary_df,
            x="Total Salary",
            y="Department",
            orientation="h",
            color="Department",
            title="Monthly Salary by Department",
            text_auto=".2s"
        )

        fig.update_layout(
            xaxis_title="Total Salary (₹)",
            yaxis_title="Department"
        )

        st.plotly_chart(fig, use_container_width=True)

    else:
        st.info("Add employees to view department and salary statistics.")

    st.divider()

elif menu == "👤 My Profile":

    employee_id = st.session_state.get("employee_id")

    if not employee_id or employee_id not in employee_directory:

        st.error(
            "Your account is not linked to a valid employee record."
        )

    else:
        employee = employee_directory[employee_id]

        employee_name = employee.get("Name", "Employee")

        st.markdown(
            f"""
            <h2 style="color:#2563eb;">
                Hi, {employee_name} 👋
            </h2>
            """,
            unsafe_allow_html=True
        )
            
        st.markdown(
            '<div class="main-title">👤 My Profile</div>',
            unsafe_allow_html=True
        )

        st.markdown(
            '<div class="subtitle">'
            'View your complete employee information.'
            '</div>',
            unsafe_allow_html=True
        )

        st.markdown("---")

        st.subheader("📋 Complete Employee Information")

        def display_employee_details(details):

            for key, value in details.items():

                label = str(key).replace("_", " ").title()

                # Display employee photograph
                if "photo" in str(key).lower() or "image" in str(key).lower():

                    if value:
                        st.markdown(f"**{label}**")

                        try:
                            st.image(value, width=180)
                        except Exception:
                            st.info("Photograph could not be displayed.")

                # Display nested dictionaries
                elif isinstance(value, dict):

                    st.markdown(f"### {label}")

                    display_employee_details(value)

                # Display lists and tuples
                elif isinstance(value, (list, tuple)):

                    if value:
                        st.write(
                            f"**{label}:**",
                            ", ".join(str(item) for item in value)
                        )
                    else:
                        st.write(f"**{label}:** N/A")

                # Display remaining values
                else:

                    if value is None or value == "":
                        value = "N/A"

                    st.write(f"**{label}:** {value}")

        display_employee_details(employee)
        st.divider()

        st.subheader("📸 Employee Photograph")

        photo_bytes = load_employee_photo(employee_id)

        if photo_bytes:
            st.image(
                photo_bytes,
                width=200
            )
        else:
            st.info("No employee photograph uploaded.")

        st.divider()

# ==========================================
# MY ATTENDANCE
# ==========================================

elif menu == "📅 My Attendance":

    import calendar

    st.markdown(
        '<div class="main-title">📅 My Attendance</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">'
        'View your personal attendance records and monthly summary.'
        '</div>',
        unsafe_allow_html=True
    )

    employee_id = st.session_state.get("employee_id")

    if not employee_id or employee_id not in employee_directory:

        st.error(
            "Your account is not linked to a valid employee record."
        )

    else:

        employee = employee_directory[employee_id]

        st.subheader(
            f"Welcome, {employee.get('Name', 'Employee')}!"
        )

        st.caption(f"Employee ID: {employee_id}")

        st.divider()

        # SELECT MONTH

        selected_month = st.date_input(
            "Select Month",
            value=datetime.today().date(),
            key="my_attendance_month"
        )

        year = selected_month.year
        month = selected_month.month

        st.subheader(
            f"📅 Attendance Calendar - {selected_month.strftime('%B %Y')}"
        )

        # ATTENDANCE LEGEND

        legend1, legend2, legend3, legend4 = st.columns(4)

        legend1.markdown("🟢 **Present**")
        legend2.markdown("🔴 **Absent**")
        legend3.markdown("🟡 **On Leave**")
        legend4.markdown("⚪ **Not Marked**")

        st.divider()

        # CALENDAR HEADINGS

        weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

        header_columns = st.columns(7)

        for index, weekday in enumerate(weekdays):
            header_columns[index].markdown(
                f"**{weekday}**"
            )

        # GENERATE MONTH CALENDAR

        month_calendar = calendar.monthcalendar(year, month)

        present_days = 0
        absent_days = 0
        leave_days = 0
        recorded_days = 0

        for week in month_calendar:

            day_columns = st.columns(7)

            for index, day in enumerate(week):

                with day_columns[index]:

                    if day == 0:
                        st.write(" ")
                        continue

                    current_date = datetime(
                        year, month, day
                    ).date()

                    date_key = current_date.strftime("%Y-%m-%d")

                    day_status = attendance_records.get(
                        date_key, {}
                    ).get(employee_id)

                    if day_status == "Present":
                        symbol = "🟢"
                        present_days += 1
                        recorded_days += 1

                    elif day_status == "Absent":
                        symbol = "🔴"
                        absent_days += 1
                        recorded_days += 1

                    elif day_status == "On Leave":
                        symbol = "🟡"
                        leave_days += 1
                        recorded_days += 1

                    else:
                        symbol = "⚪"

                    st.markdown(
                        f"**{day}**  \n{symbol}"
                    )

        st.divider()

        # MONTHLY ATTENDANCE SUMMARY

        st.subheader("📊 My Monthly Summary")

        col1, col2, col3, col4 = st.columns(4)

        col1.metric("Present", present_days)
        col2.metric("Absent", absent_days)
        col3.metric("On Leave", leave_days)
        col4.metric("Recorded Days", recorded_days)

        working_days_recorded = present_days + absent_days

        attendance_percentage = (
            (present_days / working_days_recorded) * 100
            if working_days_recorded > 0 else 0
        )

        st.metric(
            "Attendance Percentage",
            f"{attendance_percentage:.2f}%"
        )

        if recorded_days == 0:
            st.info(
                "No attendance records are available for this month."
            )

elif menu == "📝 My Leave":

    st.markdown(
        '<div class="main-title">📝 My Leave</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">Apply for leave and track your applications.</div>',
        unsafe_allow_html=True
    )

    employee_id = st.session_state.get("employee_id")

    if not employee_id or employee_id not in employee_directory:
        st.error("Your account is not linked to a valid employee record.")

    else:
        employee = employee_directory[employee_id]

        my_leaves = [
            leave for leave in leave_records
            if leave.get("Employee ID") == employee_id
        ]

        pending = sum(
            1 for leave in my_leaves
            if leave.get("Status", "Pending") == "Pending"
        )

        approved = sum(
            1 for leave in my_leaves
            if leave.get("Status") == "Approved"
        )

        rejected = sum(
            1 for leave in my_leaves
            if leave.get("Status") == "Rejected"
        )

        c1, c2, c3 = st.columns(3)
        c1.metric("Pending", pending)
        c2.metric("Approved", approved)
        c3.metric("Rejected", rejected)

        st.divider()
        st.subheader("➕ Apply for Leave")

        with st.form("my_leave_application_form"):

            leave_type = st.selectbox(
                "Leave Type",
                [
                    "Casual Leave",
                    "Sick Leave",
                    "Earned Leave",
                    "Emergency Leave",
                    "Other"
                ],
                key="my_leave_type"
            )

            col1, col2 = st.columns(2)

            with col1:
                start_date = st.date_input(
                    "From Date",
                    value=date.today(),
                    key="my_leave_start"
                )

            with col2:
                end_date = st.date_input(
                    "To Date",
                    value=date.today(),
                    key="my_leave_end"
                )

            reason = st.text_area(
                "Reason for Leave",
                key="my_leave_reason"
            )

            submit_leave = st.form_submit_button(
                "Submit Leave Application",
                use_container_width=True
            )

            if submit_leave:

                if end_date < start_date:
                    st.error("End date cannot be earlier than start date.")

                elif not reason.strip():
                    st.error("Please enter a reason for leave.")

                else:
                    overlapping = False

                    for leave in my_leaves:

                        if leave.get("Status", "Pending") in [
                            "Pending", "Approved"
                        ]:

                            existing_start = datetime.strptime(
                                leave["From Date"], "%Y-%m-%d"
                            ).date()

                            existing_end = datetime.strptime(
                                leave["To Date"], "%Y-%m-%d"
                            ).date()

                            if (
                                start_date <= existing_end
                                and end_date >= existing_start
                            ):
                                overlapping = True
                                break

                    if overlapping:
                        st.error(
                            "You already have a pending or approved "
                            "application for overlapping dates."
                        )

                    else:
                        leave_application = {
                            "Employee ID": employee_id,
                            "Employee Name": employee.get("Name", "Unknown"),
                            "Department": employee.get(
                                "Department", "Not specified"
                            ),
                            "Leave Type": leave_type,
                            "From Date": str(start_date),
                            "To Date": str(end_date),
                            "Reason": reason.strip(),
                            "Status": "Pending",
                            "Applied On": datetime.now().strftime(
                                "%d-%m-%Y %I:%M %p"
                            )
                        }

                        leave_records.append(leave_application)
                        st.session_state.leave_records = leave_records
                        save_leaves()

                        st.success("Leave application submitted!")
                        st.rerun()

        st.divider()
        st.subheader("📋 My Leave History")

        if my_leaves:

            for index, leave in enumerate(
                reversed(my_leaves)
            ):

                status = leave.get("Status", "Pending")

                with st.expander(
                    f"{leave.get('Leave Type', 'Leave')} — {status}"
                ):

                    st.write(
                        f"**Period:** {leave.get('From Date', '')} "
                        f"to {leave.get('To Date', '')}"
                    )

                    st.write(
                        f"**Reason:** {leave.get('Reason', '')}"
                    )

                    st.write(
                        f"**Applied On:** {leave.get('Applied On', '')}"
                    )

                    st.write(f"**Status:** {status}")

        else:
            st.info("You have not submitted any leave applications yet.")

elif menu == "💰 My Salary":

    st.markdown(
        '<div class="main-title">💰 My Salary</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">View your monthly salary details.</div>',
        unsafe_allow_html=True
    )

    employee_id = st.session_state.get("employee_id")

    if not employee_id or employee_id not in employee_directory:
        st.error("Your account is not linked to a valid employee record.")

    else:
        employee = employee_directory[employee_id]

        st.subheader(employee.get("Name", "Employee"))
        st.caption(f"Employee ID: {employee_id}")

        my_salary_records = salary_records.get(employee_id, {})

        if my_salary_records:

            sorted_records = sorted(
                my_salary_records.items(),
                reverse=True
            )

            latest_month, latest_details = sorted_records[0]

            st.subheader("📊 Latest Salary Overview")

            col1, col2, col3 = st.columns(3)

            col1.metric(
                "Basic Salary",
                f"₹{latest_details.get('Basic Salary', 0):,.2f}"
            )

            col2.metric(
                "Gross Salary",
                f"₹{latest_details.get('Gross Salary', 0):,.2f}"
            )

            col3.metric(
                "Net Salary",
                f"₹{latest_details.get('Net Salary', 0):,.2f}"
            )

            st.caption(f"Latest salary month: {latest_month}")

            st.divider()
            st.subheader("📋 Monthly Salary History")

            salary_table = []

            for month, details in sorted_records:

                salary_table.append({
                    "Month": month,
                    "Basic Salary": f"₹{details.get('Basic Salary', 0):,.2f}",
                    "HRA": f"₹{details.get('HRA', 0):,.2f}",
                    "Medical Allowance": f"₹{details.get('Medical Allowance', 0):,.2f}",
                    "Travel Allowance": f"₹{details.get('Travel Allowance', 0):,.2f}",
                    "Other Allowance": f"₹{details.get('Other Allowance', 0):,.2f}",
                    "Deductions": f"₹{details.get('Deductions', 0):,.2f}",
                    "Gross Salary": f"₹{details.get('Gross Salary', 0):,.2f}",
                    "Net Salary": f"₹{details.get('Net Salary', 0):,.2f}"
                })

            st.dataframe(
                salary_table,
                use_container_width=True,
                hide_index=True
            )

        else:
            st.info("No monthly salary records are available yet.")

elif menu == "📁 My Documents":

    import uuid

    st.markdown(
        '<div class="main-title">📁 My Documents</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">Upload, view and download your personal documents.</div>',
        unsafe_allow_html=True
    )

    employee_id = st.session_state.get("employee_id")

    if not employee_id or employee_id not in employee_directory:
        st.error("Your account is not linked to a valid employee record.")

    else:
        employee = employee_directory[employee_id]

        st.subheader(employee.get("Name", "Employee"))
        st.caption(f"Employee ID: {employee_id}")

        safe_employee_id = "".join(
            char for char in str(employee_id)
            if char.isalnum() or char in ("-", "_")
        )

        document_folder = (
            Path("employee_documents") / safe_employee_id
        )

        document_folder.mkdir(
            parents=True,
            exist_ok=True
        )

        st.divider()
        st.subheader("📤 Upload Documents")

        uploaded_files = st.file_uploader(
            "Choose your documents",
            type=[
                "pdf", "png", "jpg", "jpeg",
                "doc", "docx", "xls", "xlsx", "txt"
            ],
            accept_multiple_files=True,
            key="my_document_uploader"
        )

        if st.button(
            "Upload Selected Documents",
            use_container_width=True
        ):

            if uploaded_files:

                for uploaded_file in uploaded_files:

                    original_name = Path(
                        uploaded_file.name
                    ).name

                    saved_name = (
                        f"{uuid.uuid4().hex}__{original_name}"
                    )

                    file_path = document_folder / saved_name

                    file_path.write_bytes(
                        uploaded_file.getvalue()
                    )

                st.success("Your documents have been uploaded!")
                st.rerun()

            else:
                st.warning("Please select at least one document.")

        st.divider()
        st.subheader("📂 My Uploaded Documents")

        saved_documents = sorted(
            document_folder.iterdir()
        )

        saved_documents = [
            file for file in saved_documents
            if file.is_file()
        ]

        if saved_documents:

            for document in saved_documents:

                original_name = document.name.split(
                    "__", 1
                )[-1]

                col1, col2 = st.columns([3, 1])

                with col1:
                    st.write(f"📄 {original_name}")

                with col2:
                    st.download_button(
                        "⬇️ Download",
                        data=document.read_bytes(),
                        file_name=original_name,
                        key=f"download_{document.name}",
                        use_container_width=True
                    )

        else:
            st.info("You have not uploaded any documents yet.")

# ==========================================
# ADD EMPLOYEE
# ==========================================

elif menu == "➕ Add Employee":

    st.markdown(
        '<div class="main-title">➕ Add New Employee</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">Register a new employee in OrgSync.</div>',
        unsafe_allow_html=True
    )


    with st.form("add_employee_form"):

        st.subheader("Employee Information")

        col1, col2 = st.columns(2)

        with col1:

            emp_id = st.text_input(
                "Employee ID (Automatically Generated)",
                value=generate_employee_id(),
                disabled=True
            )

            name = st.text_input("Employee Name")

            department = st.selectbox(
                "Department",
                options=departments if departments else ["Create a department first"]
            )

            gender = st.selectbox(
                "Gender",
                ["Select Gender", "Male", "Female", "Other", "Prefer not to say"]
            )

        with col2:

            salary = st.number_input(
                "Salary (₹)",
                min_value=0.01,
                value=10000.0,
                step=1000.0
            )

            dob = st.date_input(
                "Date of Birth",
                value=date(2000, 1, 1),
                min_value=date(1950, 1, 1),
                max_value=date.today()
            )

            joining_date = st.date_input(
                "Joining Date",
                value=date.today(),
                min_value=date(1950, 1, 1)
            )

            employee_photo_upload = st.file_uploader(
                "Upload Employee Photograph (Optional)",
                type=["jpg", "jpeg", "png"],
                key="add_employee_photo"
            )

            if employee_photo_upload is not None:
                st.image(
                    employee_photo_upload,
                    width=180,
                    caption="Employee Photograph Preview"
                )

        st.divider()

        st.subheader("📞 Contact Information")

        email = st.text_input("Email Address")
        phone = st.text_input("Phone Number")

        st.subheader("🏠 Address Information")

        street = st.text_input("Street Address")

        col3, col4 = st.columns(2)

        with col3:
            city = st.text_input("City")

            state = st.selectbox(
                "State",
                [
                    "Select State",
                    "Andhra Pradesh",
                    "Arunachal Pradesh",
                    "Assam",
                    "Bihar",
                    "Chhattisgarh",
                    "Goa",
                    "Gujarat",
                    "Haryana",
                    "Himachal Pradesh",
                    "Jharkhand",
                    "Karnataka",
                    "Kerala",
                    "Madhya Pradesh",
                    "Maharashtra",
                    "Manipur",
                    "Meghalaya",
                    "Mizoram",
                    "Nagaland",
                    "Odisha",
                    "Punjab",
                    "Rajasthan",
                    "Sikkim",
                    "Tamil Nadu",
                    "Telangana",
                    "Tripura",
                    "Uttar Pradesh",
                    "Uttarakhand",
                    "West Bengal"
                ]
            )

        with col4:
            pin_code = st.text_input("PIN Code")

        st.divider()

        st.subheader("💼 Professional Information")

        job_title = st.text_input("Job Title")

        employment_status = st.selectbox(
            "Employment Status",
            ["Select Status", "Active", "On Leave", "Resigned"]
        )

        st.divider()

        st.subheader("🎓 Education Information")

        qualification = st.text_input("Highest Qualification")
        institution = st.text_input("Institution Name")

        st.divider()

        st.subheader("🛠️ Skills")

        technical_skills = st.text_area(
            "Technical Skills",
            placeholder="Example: Python, SQL, Excel"
        )

        professional_skills = st.text_area(
            "Professional Skills",
            placeholder="Example: Communication, Teamwork"
        )

        st.divider()

        st.subheader("🚨 Emergency Contact (Optional)")

        emergency_name = st.text_input("Emergency Contact Name")

        emergency_relationship = st.text_input(
            "Relationship with Employee"
        )

        emergency_phone = st.text_input(
            "Emergency Contact Phone Number"
        )

        st.divider()

        submitted = st.form_submit_button(
            "➕ Add Employee",
            use_container_width=True
        )

        if submitted:

            emp_id = emp_id.strip().upper()

            if (
                not emp_id
                or not name.strip()
                or department not in departments
                or gender == "Select Gender"
                or not email.strip()
                or not phone.strip()
                or not street.strip()
                or not city.strip()
                or state == "Select State"
                or not pin_code.strip()
                or not job_title.strip()
                or employment_status == "Select Status"
                or not qualification.strip()
                or not institution.strip()
                or not technical_skills.strip()
                or not professional_skills.strip()
            ):

                st.error("Please fill in all required fields.")

            elif emp_id in employee_directory:

                st.error("Employee ID already exists!")

            elif joining_date < dob:

                st.error(
                    "Joining date cannot be before date of birth."
                )

            else:

                try:

                    photo_path = ""

                    if employee_photo_upload is not None:

                        saved_photo_path = save_employee_photo(
                            emp_id,
                            employee_photo_upload
                        )

                        photo_path = str(saved_photo_path)

                    employee_directory[emp_id] = {
                        "Name": name.strip(),
                        "Photo": photo_path,
                        "Department": department.strip(),
                        "Gender": gender,
                        "Salary": salary,
                        "Dates": (
                            dob.strftime("%d-%m-%Y"),
                            joining_date.strftime("%d-%m-%Y")
                        ),
                        "Contact": {
                            "Email": email,
                            "Phone": phone
                        },
                        "Address": {
                            "Street": street,
                            "City": city,
                            "State": state,
                            "PIN Code": pin_code
                        },
                        "Professional": {
                            "Job Title": job_title,
                            "Employment Status": employment_status
                        },
                        "Education": {
                            "Qualification": qualification,
                            "Institution": institution
                        },
                        "Skills": {
                            "Technical": technical_skills,
                            "Professional": professional_skills
                        },
                        "Emergency Contact": {
                            "Name": emergency_name,
                            "Relationship": emergency_relationship,
                            "Phone": emergency_phone
                        }
                    }

                    save_employees()

                    if employee_photo_upload is not None:

                        log_activity(
                            st.session_state.username,
                            "Employee Photo Updated",
                            f"Photograph uploaded for {name} ({emp_id})"
                        )

                    log_activity(
                        st.session_state.username,
                        "Employee Added",
                        f"Added employee: {name} ({emp_id})"
                    )

                    st.success("Employee added successfully!")
                    st.rerun()

                except (ValueError, OSError) as error:

                    st.error(
                        f"Unable to add employee: {error}"
                    )


# ==========================================
# EMPLOYEE DIRECTORY - ADVANCED SEARCH & FILTERS
# ==========================================

elif menu == "📋 Employee Directory":

    st.markdown(
        '<div class="main-title">📋 Employee Directory</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">'
        'Search, filter and explore employee profiles.'
        '</div>',
        unsafe_allow_html=True
    )

    if employee_directory:

        # ----------------------------------
        # SEARCH
        # ----------------------------------

        st.subheader("🔍 Search Employees")

        search = st.text_input(
            "Search by Employee ID, Name or Department",
            placeholder="Enter employee name, ID or department..."
        ).strip().lower()

        st.divider()

        # ----------------------------------
        # FILTERS
        # ----------------------------------

        st.subheader("⚙️ Advanced Filters")

        department_names = sorted(set(
            emp.get("Department", "Not specified")
            for emp in employee_directory.values()
        ))

        salaries = [
            float(emp["Salary"])
            for emp in employee_directory.values()
        ]

        min_salary = min(salaries)
        max_salary = max(salaries)

        col1, col2 = st.columns(2)

        with col1:

            selected_departments = st.multiselect(
                "🏢 Filter by Department",
                options=department_names,
                placeholder="Select departments"
            )

        with col2:

            sort_option = st.selectbox(
                "↕️ Sort Employees By",
                [
                    "Name (A-Z)",
                    "Name (Z-A)",
                    "Salary (Low to High)",
                    "Salary (High to Low)",
                    "Joining Date (Newest First)",
                    "Joining Date (Oldest First)"
                ]
            )

        # ----------------------------------
        # SALARY RANGE FILTER
        # ----------------------------------

        st.markdown("**💰 Salary Range Filter**")

        if min_salary < max_salary:

            salary_range = st.slider(
                "Select salary range (₹)",
                min_value=min_salary,
                max_value=max_salary,
                value=(min_salary, max_salary),
                step=1000.0
            )

        else:

            salary_range = (min_salary, max_salary)

            st.caption(
                f"All employees currently have the same salary: "
                f"₹{min_salary:,.2f}"
            )

        st.divider()

        # ----------------------------------
        # APPLY FILTERS
        # ----------------------------------

        filtered_employees = []

        for emp_id, details in employee_directory.items():

            # Search filter

            if search and not (
                search in emp_id.lower()
                or search in details["Name"].lower()
                or search in details["Department"].lower()
            ):
                continue

            # Department filter

            if (
                selected_departments
                and details["Department"] not in selected_departments
            ):
                continue

            # Salary filter

            salary = float(details["Salary"])

            if not (
                salary_range[0] <= salary <= salary_range[1]
            ):
                continue

            filtered_employees.append((emp_id, details))

        # ----------------------------------
        # SORTING
        # ----------------------------------

        if sort_option == "Name (A-Z)":

            filtered_employees.sort(
                key=lambda x: x[1]["Name"].lower()
            )

        elif sort_option == "Name (Z-A)":

            filtered_employees.sort(
                key=lambda x: x[1]["Name"].lower(),
                reverse=True
            )

        elif sort_option == "Salary (Low to High)":

            filtered_employees.sort(
                key=lambda x: float(x[1]["Salary"])
            )

        elif sort_option == "Salary (High to Low)":

            filtered_employees.sort(
                key=lambda x: float(x[1]["Salary"]),
                reverse=True
            )

        elif sort_option == "Joining Date (Newest First)":

            filtered_employees.sort(
                key=lambda x: datetime.strptime(
                    x[1]["Dates"][1], "%d-%m-%Y"
                ),
                reverse=True
            )

        elif sort_option == "Joining Date (Oldest First)":

            filtered_employees.sort(
                key=lambda x: datetime.strptime(
                    x[1]["Dates"][1], "%d-%m-%Y"
                )
            )

        # ----------------------------------
        # RESULTS SUMMARY
        # ----------------------------------

        st.subheader("👥 Employee Results")

        result_col1, result_col2 = st.columns(2)

        with result_col1:

            st.metric(
                "Matching Employees",
                len(filtered_employees)
            )

        with result_col2:

            st.metric(
                "Total Employees",
                len(employee_directory)
            )

        st.divider()

        # ----------------------------------
        # EMPLOYEE PROFILE CARDS
        # ----------------------------------

        if filtered_employees:

            for i in range(0, len(filtered_employees), 2):

                cols = st.columns(2)

                for j in range(2):

                    if i + j < len(filtered_employees):

                        emp_id, details = filtered_employees[i + j]

                        with cols[j]:

                            with st.container(
                                height=720,
                                border=True,
                                key=f"employee_card_{emp_id}"
                            ):

                                st.markdown("##### 👤 EMPLOYEE PROFILE")

                                st.subheader(details["Name"])

                                employee_photo = load_employee_photo(emp_id)

                                if employee_photo:

                                    photo_image = Image.open(
                                        BytesIO(employee_photo)
                                    ).convert("RGB")

                                    # Make every employee photo the same dimensions
                                    photo_image = ImageOps.fit(
                                        photo_image,
                                        (260, 300)
                                    )

                                    st.image(
                                        photo_image,
                                        width=130
                                    )

                                else:

                                    st.caption("📷 No employee photograph uploaded.")
                                st.caption(
                                    f"Employee ID: {emp_id}"
                                )

                                st.divider()

                                professional = details.get("Professional", {})

                                st.markdown(
                                    f"🏢 **Department:** "
                                    f"{details['Department']}"
                                )

                                st.markdown(
                                    f"🚻 **Gender:** "
                                    f"{details.get('Gender', 'Not specified')}"
                                )

                                st.markdown(
                                    f"💰 **Salary:** "
                                    f"₹{details['Salary']:,.2f}"
                                )

                                st.markdown(
                                    f"🎂 **Date of Birth:** "
                                    f"{details['Dates'][0]}"
                                )

                                st.markdown(
                                    f"📅 **Joining Date:** "
                                    f"{details['Dates'][1]}"
                                )


                                with st.expander("📞 Contact & Address Details"):

                                    contact = details.get("Contact", {})
                                    address = details.get("Address", {})

                                    st.write("**Email:**", contact.get("Email", "Not available"))
                                    st.write("**Phone:**", contact.get("Phone", "Not available"))

                                    st.write("**Street:**", address.get("Street", "Not available"))
                                    st.write("**City:**", address.get("City", "Not available"))
                                    st.write("**State:**", address.get("State", "Not available"))
                                    st.write("**PIN Code:**", address.get("PIN Code", "Not available"))

                                with st.expander("💼 Professional Details"):

                                    professional = details.get("Professional", {})

                                    st.write("**Job Title:**", professional.get("Job Title", "Not available"))
                                    st.write("**Employment Status:**", professional.get("Employment Status", "Not available"))

                                with st.expander("🎓 Education & Skills"):

                                    education = details.get("Education", {})
                                    skills = details.get("Skills", {})

                                    st.write("**Qualification:**", education.get("Qualification", "Not available"))
                                    st.write("**Institution:**", education.get("Institution", "Not available"))

                                    st.write("**Technical Skills:**", skills.get("Technical", "Not available"))
                                    st.write("**Professional Skills:**", skills.get("Professional", "Not available"))

                                with st.expander("🚨 Emergency Contact"):

                                    emergency = details.get("Emergency Contact", {})

                                    st.write("**Name:**", emergency.get("Name") or "Not provided")
                                    st.write("**Relationship:**", emergency.get("Relationship") or "Not provided")
                                    st.write("**Phone:**", emergency.get("Phone") or "Not provided")


        else:
            st.warning("Please fill in all required fields.")

    else:

        st.info(
            "No employee records found. "
            "Add an employee to get started."
        )


# ==========================================
# SEARCH EMPLOYEE
# ==========================================

elif menu == "🔍 Search Employee":

    st.markdown(
        '<div class="main-title">🔍 Search Employee</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">Find employee information using their ID.</div>',
        unsafe_allow_html=True
    )

    emp_id = st.text_input("Enter Employee ID").strip().upper()

    if st.button("🔍 Search Employee", use_container_width=True):

        if emp_id in employee_directory:

            details = employee_directory[emp_id]

            st.success("Employee found successfully!")

            st.divider()

            st.subheader(details["Name"])

            col1, col2 = st.columns(2)

            with col1:

                st.write("**Employee ID:**", emp_id)
                st.write("**Name:**", details["Name"])
                st.write("**Department:**", details["Department"])
                st.write("**Gender:**", details.get("Gender", "Not specified"))

            with col2:

                st.write("**Salary:**", f"₹{details['Salary']:,.2f}")
                st.write("**Date of Birth:**", details["Dates"][0])
                st.write("**Joining Date:**", details["Dates"][1])

            st.divider()

            with st.expander("📞 Contact & Address Details"):

                contact = details.get("Contact", {})
                address = details.get("Address", {})

                st.write("**Email:**", contact.get("Email", "Not available"))
                st.write("**Phone:**", contact.get("Phone", "Not available"))

                st.write("**Street:**", address.get("Street", "Not available"))
                st.write("**City:**", address.get("City", "Not available"))
                st.write("**State:**", address.get("State", "Not available"))
                st.write("**PIN Code:**", address.get("PIN Code", "Not available"))

            with st.expander("💼 Professional Details"):

                professional = details.get("Professional", {})

                st.write("**Job Title:**", professional.get("Job Title", "Not available"))
                st.write("**Employment Status:**", professional.get("Employment Status", "Not available"))

            with st.expander("🎓 Education & Skills"):

                education = details.get("Education", {})
                skills = details.get("Skills", {})

                st.write("**Qualification:**", education.get("Qualification", "Not available"))
                st.write("**Institution:**", education.get("Institution", "Not available"))

                st.write("**Technical Skills:**", skills.get("Technical", "Not available"))
                st.write("**Professional Skills:**", skills.get("Professional", "Not available"))

            with st.expander("🚨 Emergency Contact"):

                emergency = details.get("Emergency Contact", {})

                st.write("**Name:**", emergency.get("Name") or "Not provided")
                st.write("**Relationship:**", emergency.get("Relationship") or "Not provided")
                st.write("**Phone:**", emergency.get("Phone") or "Not provided")

        else:
            st.error("Employee not found!")


# ==========================================
# UPDATE EMPLOYEE
# ==========================================

elif menu == "✏️ Update Employee":

    st.markdown(
        '<div class="main-title">✏️ Update Employee Details</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">Edit existing employee information.</div>',
        unsafe_allow_html=True
    )

    if employee_directory:

        emp_id = st.selectbox(
            "Select Employee ID",
            list(employee_directory.keys())
        )

        details = employee_directory[emp_id]

        st.divider()

        contact = details.get("Contact", {})
        address = details.get("Address", {})
        professional = details.get("Professional", {})
        education = details.get("Education", {})
        skills = details.get("Skills", {})
        emergency = details.get("Emergency Contact", {})

        with st.form("update_employee_form"):

            col1, col2 = st.columns(2)

            with col1:

                name = st.text_input(
                    "Employee Name",
                    value=details["Name"]
                )

                department = st.text_input(
                    "Department",
                    value=details["Department"]
                )

                gender_options = [
                    "Male",
                    "Female",
                    "Other",
                    "Prefer not to say"
                ]

                current_gender = details.get("Gender", "Prefer not to say")

                gender_index = (
                    gender_options.index(current_gender)
                    if current_gender in gender_options
                    else 3
                )

                gender = st.selectbox(
                    "Gender",
                    gender_options,
                    index=gender_index
                )
                salary = st.number_input(
                    "Salary (₹)",
                    min_value=0.01,
                    value=float(details["Salary"])
                )

            with col2:

                dob = st.text_input(
                    "Date of Birth (DD-MM-YYYY)",
                    value=details["Dates"][0]
                )

                joining_date = st.text_input(
                    "Joining Date (DD-MM-YYYY)",
                    value=details["Dates"][1]
                )


            st.divider()
            st.subheader("📞 Contact Information")

            email = st.text_input(
                "Email Address",
                value=contact.get("Email", "")
            )

            phone = st.text_input(
                "Phone Number",
                value=contact.get("Phone", "")
            )

            st.divider()
            st.subheader("🏠 Address Information")

            street = st.text_input(
                "Street Address",
                value=address.get("Street", "")
            )

            col3, col4 = st.columns(2)

            with col3:
                city = st.text_input(
                    "City",
                    value=address.get("City", "")
                )

            with col4:
                indian_states = [
                    "Andhra Pradesh", "Arunachal Pradesh", "Assam",
                    "Bihar", "Chhattisgarh", "Goa", "Gujarat",
                    "Haryana", "Himachal Pradesh", "Jharkhand",
                    "Karnataka", "Kerala", "Madhya Pradesh",
                    "Maharashtra", "Manipur", "Meghalaya", "Mizoram",
                    "Nagaland", "Odisha", "Punjab", "Rajasthan",
                    "Sikkim", "Tamil Nadu", "Telangana", "Tripura",
                    "Uttar Pradesh", "Uttarakhand", "West Bengal"
                ]

                current_state = address.get("State", "")

                if current_state and current_state not in indian_states:
                    indian_states.append(current_state)

                state = st.selectbox(
                    "State",
                    indian_states,
                    index=(
                        indian_states.index(current_state)
                        if current_state in indian_states
                        else 0
                    )
                )

            pin_code = st.text_input(
                "PIN Code",
                value=address.get("PIN Code", "")
            )

            st.divider()
            st.subheader("💼 Professional Details")

            job_title = st.text_input(
                "Job Title",
                value=professional.get("Job Title", "")
            )

            status_options = ["Active", "On Leave", "Resigned"]
            current_status = professional.get("Employment Status", "Active")

            if current_status not in status_options:
                status_options.append(current_status)

            employment_status = st.selectbox(
                "Employment Status",
                status_options,
                index=status_options.index(current_status)
            )

            st.divider()
            st.subheader("🎓 Education Details")

            qualification = st.text_input(
                "Highest Qualification",
                value=education.get("Qualification", "")
            )

            institution = st.text_input(
                "Institution Name",
                value=education.get("Institution", "")
            )

            st.divider()
            st.subheader("🛠️ Skills")

            technical_skills = st.text_area(
                "Technical Skills",
                value=skills.get("Technical", "")
            )

            professional_skills = st.text_area(
                "Professional Skills",
                value=skills.get("Professional", "")
            )

            st.divider()
            st.subheader("🚨 Emergency Contact")

            emergency_name = st.text_input(
                "Emergency Contact Name",
                value=emergency.get("Name", "")
            )

            emergency_relationship = st.text_input(
                "Relationship",
                value=emergency.get("Relationship", "")
            )

            emergency_phone = st.text_input(
                "Emergency Contact Phone",
                value=emergency.get("Phone", "")
            )

            submitted = st.form_submit_button(
                "💾 Save Changes",
                use_container_width=True
            )

            if submitted:

                if (
                    not name.strip()
                    or not department.strip()
                    or not salary
                    or not email.strip()
                    or not phone.strip()
                    or not street.strip()
                    or not city.strip()
                    or not pin_code.strip()
                    or not job_title.strip()
                    or not qualification.strip()
                    or not institution.strip()
                    or not technical_skills.strip()
                    or not professional_skills.strip()
                ):
                    st.error("Please fill all required fields.")

                elif not valid_date(dob) or not valid_date(joining_date):

                    st.error("Please enter valid dates in DD-MM-YYYY format.")

                elif salary <= 0:

                    st.error("Salary must be greater than zero.")

                else:

                    dob_obj = datetime.strptime(
                        dob, "%d-%m-%Y"
                    ).date()

                    join_obj = datetime.strptime(
                        joining_date, "%d-%m-%Y"
                    ).date()

                    if join_obj < dob_obj:

                        st.error("Joining date cannot be before date of birth.")

                    else:

                        details["Name"] = name.strip()
                        details["Department"] = department.strip()
                        details["Gender"] = gender
                        details["Salary"] = salary
                        details["Dates"] = (dob, joining_date)
                        details["Contact"] = {
                            "Email": email.strip(),
                            "Phone": phone.strip()
                        }

                        details["Address"] = {
                            "Street": street.strip(),
                            "City": city.strip(),
                            "State": state,
                            "PIN Code": pin_code.strip()
                        }
                        details["Professional"] = {
                            "Job Title": job_title.strip(),
                            "Employment Status": employment_status
                        }
                        details["Education"] = {
                            "Qualification": qualification.strip(),
                            "Institution": institution.strip()
                        }
                        details["Skills"] = {
                            "Technical": technical_skills.strip(),
                            "Professional": professional_skills.strip()
                        }
                        details["Emergency Contact"] = {
                            "Name": emergency_name.strip(),
                            "Relationship": emergency_relationship.strip(),
                            "Phone": emergency_phone.strip()
                        }
                        save_employees()

                        st.success("Employee updated successfully!")
                        st.rerun()


        st.divider()

        st.subheader("📸 Update Employee Photograph")

        current_photo = load_employee_photo(emp_id)

        if current_photo:

            st.image(
                current_photo,
                width=150,
                caption="Current Employee Photograph"
            )

        else:

            st.info("No photograph uploaded for this employee.")

        new_employee_photo = st.file_uploader(
            "Upload New Photograph",
            type=["jpg", "jpeg", "png"],
            key=f"update_photo_{emp_id}"
        )

        if new_employee_photo is not None:

            st.image(
                new_employee_photo,
                caption="New Photograph Preview",
                width=180
            )

        if st.button(
            "💾 Save New Photograph",
            key=f"save_photo_{emp_id}",
            use_container_width=True
        ):

            if new_employee_photo is None:

                st.warning("Please select a photograph first.")

            else:

                try:

                    save_employee_photo(
                        emp_id,
                        new_employee_photo
                    )

                    log_activity(
                        st.session_state.username,
                        "Employee Photo Updated",
                        f"Photograph updated for "
                        f"{details['Name']} ({emp_id})"
                    )

                    st.success(
                        "Employee photograph updated successfully!"
                    )

                    st.rerun()

                except (ValueError, OSError) as error:

                    st.error(
                        f"Unable to update photograph: {error}"
                    )

        if current_photo:

            st.divider()

            st.subheader("🗑️ Remove Employee Photograph")

            confirm_remove_photo = st.checkbox(
                "I confirm that I want to remove this employee's photograph.",
                key=f"confirm_remove_photo_{emp_id}"
            )

            if st.button(
                "🗑️ Remove Photograph",
                key=f"remove_photo_{emp_id}",
                use_container_width=True
            ):

                if not confirm_remove_photo:

                    st.warning(
                        "Please confirm before removing the photograph."
                    )

                else:

                    photo_path = get_employee_photo_path(emp_id)

                    if photo_path and photo_path.exists():

                        try:

                            photo_path.unlink()

                            log_activity(
                                st.session_state.username,
                                "Employee Photo Removed",
                                f"Photograph removed for "
                                f"{details['Name']} ({emp_id})"
                            )

                            st.success(
                                "Employee photograph removed successfully!"
                            )

                            st.rerun()

                        except OSError as error:

                            st.error(
                                f"Unable to remove photograph: {error}"
                            )

                    else:

                        st.info("No saved photograph found.")

    else:
        st.info("No employees available to update.")


# ==========================================
# DELETE EMPLOYEE
# ==========================================

elif menu == "🗑️ Delete Employee":

    st.markdown(
        '<div class="main-title">🗑️ Delete Employee</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">Remove an employee from the directory.</div>',
        unsafe_allow_html=True
    )

    if employee_directory:

        emp_id = st.selectbox(
            "Select Employee ID to delete",
            list(employee_directory.keys())
        )

        details = employee_directory[emp_id]

        st.warning(
            f"Employee selected: {details['Name']} "
            f"({details['Department']})"
        )

        confirm = st.checkbox(
            "I confirm that I want to delete this employee."
        )

        if st.button(
            "🗑️ Delete Employee",
            type="primary",
            use_container_width=True
        ):

            if confirm:
                # Delete the employee's saved photograph

                photo_path = get_employee_photo_path(emp_id)

                if photo_path and photo_path.exists():
                    photo_path.unlink()

                photo_path = get_employee_photo_path(emp_id)

                if photo_path and photo_path.exists():

                    try:
                        photo_path.unlink()

                    except OSError as error:
                        st.warning(
                            f"Could not delete employee photograph: {error}"
                        )

                st.session_state.pop(
                    f"saved_photo_signature_{emp_id}",
                    None
                )

                # Delete employee record
                del employee_directory[emp_id]

                # Delete the employee's salary history
                salary_records.pop(emp_id, None)

                # Update session state
                st.session_state.salary_records = salary_records

                # Save both updated files
                save_salaries()
                save_employees()

                log_activity(
                    st.session_state.username,
                    "Employee Deleted",
                    f"Deleted employee: {details['Name']} ({emp_id})"
                )

                st.success("Employee deleted successfully!")
                st.rerun()

            else:
                st.error("Please confirm deletion first.")

    else:
        st.info("No employees available to delete.")

# ==========================================
# PDF EMPLOYEE REPORTS
# ==========================================

elif menu == "📄 PDF Reports":

    st.markdown("## 📄 Employee PDF Reports")

    st.write(
        "Generate and download a professional PDF "
        "containing your employee records."
    )

    if employee_directory:

        employee_data = list(employee_directory.items())

        st.metric(
            "Total Employees",
            len(employee_data)
        )

        st.metric(
            "Total Salary",
            f"₹{sum(
                details.get('Salary', 0)
                for _, details in employee_data
            ):,.2f}"
        )

        st.divider()

        st.markdown("### Report Preview")

        st.dataframe(
            [
                {
                    "Employee ID": emp_id,
                    "Name": details.get("Name", ""),
                    "Department": details.get("Department", ""),
                    "Gender": details.get("Gender", "Not specified"),
                    "Salary": details.get("Salary", 0)
                }
                for emp_id, details in employee_data
            ],
            use_container_width=True,
            hide_index=True
        )

        pdf_file = generate_employee_pdf(employee_data)

        st.download_button(
            label="📥 Download Employee Report (PDF)",
            data=pdf_file,
            file_name="OrgSync_Employee_Report.pdf",
            mime="application/pdf",
            use_container_width=True
        )

    else:

        st.info("No employee records available to generate a report.")



# ==========================================
# EMPLOYEE ID CARD GENERATOR
# ==========================================

elif menu == "🪪 Employee ID Cards":

    st.markdown(
        '<div class="main-title">🪪 Employee ID Cards</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">'
        'Generate and download professional employee ID cards.'
        '</div>',
        unsafe_allow_html=True
    )

    if employee_directory:

        st.subheader("👤 Select Employee")

        selected_employee = st.selectbox(
            "Choose Employee",
            list(employee_directory.keys()),
            format_func=lambda emp_id: (
                f"{employee_directory[emp_id]['Name']} ({emp_id})"
            ),
            key="id_card_employee"
        )

        details = employee_directory[selected_employee]
        # HR CHIEF APPROVAL

        st.subheader("✍️ HR Chief Approval")

        approval_record = details.get(
            "ID Card Approval", {}
        )

        current_role = st.session_state.get(
            "user_role", "Employee"
        )

        if current_role in ["Admin", "HR"]:

            if not approval_record.get("approved", False):

                if st.button(
                    "✅ Approve ID Card",
                    key=f"approve_id_card_{selected_employee}",
                    use_container_width=True
                ):

                    approval_record = {
                        "approved": True,
                        "hr_chief": "Dr. Deb Bajaj",
                        "approved_by": st.session_state.get(
                            "username", "Unknown"
                        ),
                        "approved_at": datetime.now().strftime(
                            "%d-%m-%Y %I:%M %p"
                        )
                    }

                    details["ID Card Approval"] = approval_record

                    save_employees()

                    log_activity(
                        st.session_state.get("username", "Unknown"),
                        "Employee ID Card Approved",
                        f"ID Card approved for {selected_employee}"
                    )

                    st.success(
                        "Employee ID Card approved successfully!"
                    )

                    st.rerun()

            else:

                st.success(
                    "Approved by HR Chief: Dr. Deb Bajaj"
                )

                st.caption(
                    f"Approval date: "
                    f"{approval_record.get('approved_at', '')}"
                )

        else:

            if approval_record.get("approved", False):

                st.success(
                    "Approved by HR Chief: Dr. Deb Bajaj"
                )

                st.caption(
                    f"Approval date: "
                    f"{approval_record.get('approved_at', '')}"
                )

            else:

                st.warning(
                    "This ID Card is awaiting HR approval."
                )
        st.divider()

        st.subheader("📸 Upload Employee Photograph")

        uploaded_photo = st.file_uploader(
            "Choose Employee Photo",
            type=["jpg", "jpeg", "png"],
            key=f"id_card_photo_{selected_employee}"
        )

        photo_state_key = f"saved_photo_signature_{selected_employee}"

        if uploaded_photo is not None:

            photo_signature = hashlib.sha256(
                uploaded_photo.getvalue()
            ).hexdigest()

            if st.session_state.get(photo_state_key) != photo_signature:

                try:
                    save_employee_photo(
                        selected_employee,
                        uploaded_photo
                    )

                    st.session_state[photo_state_key] = photo_signature
                    log_activity(
                        st.session_state.username,
                        "Employee Photo Updated",
                        f"Photograph uploaded or updated for "
                        f"{employee_directory[selected_employee]['Name']} "
                        f"({selected_employee})"
                    )
                    st.success("Employee photograph saved successfully!")

                except (ValueError, OSError) as error:
                    st.error(f"Unable to save photograph: {error}")

        # Load previously saved photograph
        photo_bytes = load_employee_photo(selected_employee)

        # EMPLOYEE DETAILS

        st.subheader("📋 Employee Information")

        col1, col2 = st.columns(2)

        with col1:

            st.write("**Name:**", details.get("Name", ""))
            st.write("**Employee ID:**", selected_employee)
            st.write("**Department:**", details.get("Department", ""))
            designation = details.get(
                "Professional", {}
            ).get("Job Title", "Not specified")

            st.write("**Designation:**", designation)
        with col2:

            st.write(
                "**Gender:**",
                details.get("Gender", "Not specified")
            )

            dates = details.get("Dates", ("", ""))

            st.write(
                "**Joining Date:**",
                dates[1] if len(dates) > 1 else "Not specified"
            )

        st.divider()

        # ID CARD PREVIEW

        st.subheader("👀 ID Card Preview")

        preview_col1, preview_col2 = st.columns([1, 2])

        with preview_col1:

            if photo_bytes:
                st.image(
                    photo_bytes,
                    caption="Employee Photograph",
                    width=160
                )
            else:
                st.info("No employee photograph uploaded.")

        with preview_col2:

            st.markdown(
                f"""
                **OrgSync Employee ID Card**

                **Name:** {details.get('Name', '')}

                **Employee ID:** {selected_employee}

                **Department:** {details.get('Department', '')}

                **Designation:** {designation}

                **Gender:** {details.get('Gender', 'Not specified')}

                **HR Chief Approval:** {
                    'Approved by Dr. Deb Bajaj'
                    if details.get('ID Card Approval', {}).get('approved', False)
                    else 'Pending Approval'
                }
                """
            )

        st.divider()

        # GENERATE AND DOWNLOAD PDF

        id_card_pdf = generate_employee_id_card(
            selected_employee,
            details,
            photo_bytes
        )

        st.download_button(
            label="📥 Download Employee ID Card (PDF)",
            data=id_card_pdf,
            file_name=f"OrgSync_ID_Card_{selected_employee}.pdf",
            mime="application/pdf",
            use_container_width=True
        )

        st.divider()

        st.subheader("📱 Download Employee QR Code")

        qr_download = generate_employee_qr(selected_employee)

        st.download_button(
            label="📥 Download QR Code (PNG)",
            data=qr_download,
            file_name=f"OrgSync_QR_{selected_employee}.png",
            mime="image/png",
            key=f"download_qr_{selected_employee}",
            use_container_width=True
        )

        st.divider()

        st.subheader("📦 Bulk ID Card Download")

        if st.button(
            "🪪 Generate All Employee ID Cards",
            use_container_width=True
        ):

            all_cards_buffer = BytesIO()

            with zipfile.ZipFile(
                all_cards_buffer,
                "w",
                compression=zipfile.ZIP_DEFLATED
            ) as cards_zip:

                for emp_id, emp_details in employee_directory.items():

                    # Load saved employee photograph
                    employee_photo = load_employee_photo(emp_id)

                    # Generate individual PDF
                    employee_card = generate_employee_id_card(
                        emp_id,
                        emp_details,
                        employee_photo
                    )

                    # Create a safe filename
                    safe_id = "".join(
                        character
                        for character in str(emp_id)
                        if character.isalnum() or character in "-_"
                    )

                    cards_zip.writestr(
                        f"OrgSync_ID_Card_{safe_id}.pdf",
                        employee_card.getvalue()
                    )

            all_cards_buffer.seek(0)

            st.success(
                f"Generated ID cards for "
                f"{len(employee_directory)} employees!"
            )

            st.download_button(
                label="📥 Download All ID Cards (ZIP)",
                data=all_cards_buffer,
                file_name="OrgSync_All_Employee_ID_Cards.zip",
                mime="application/zip",
                use_container_width=True
            )

        log_card_key = f"id_card_generated_{selected_employee}"

        if st.button(
            "🪪 Generate ID Card",
            use_container_width=True
        ):

            log_activity(
                st.session_state.username,
                "Employee ID Card Generated",
                f"Generated ID card for "
                f"{details.get('Name', 'Unknown')} ({selected_employee})"
            )

            st.success("Employee ID card generated successfully!")

    else:

        st.info(
            "Please add employees before generating ID cards."
        )



# ==========================================
# QR CODE SCANNER
# ==========================================

elif menu == "📷 QR Code Scanner":

    st.markdown(
        '<div class="main-title">📷 QR Code Scanner</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">'
        'Scan employee ID card QR codes to retrieve employee information.'
        '</div>',
        unsafe_allow_html=True
    )

    st.subheader("🔍 Scan Employee QR Code")

    scan_method = st.radio(
        "Choose Scanning Method",
        ["Upload QR Image", "Use Camera"],
        horizontal=True
    )

    qr_file = None

    if scan_method == "Upload QR Image":

        qr_file = st.file_uploader(
            "Upload Employee QR Code",
            type=["png", "jpg", "jpeg"],
            key="qr_upload_scanner"
        )

    else:

        qr_file = st.camera_input(
            "Capture Employee QR Code",
            key="qr_camera_scanner"
        )

    if qr_file is not None:

        try:

            # Read uploaded image
            image_bytes = np.frombuffer(
                qr_file.getvalue(),
                dtype=np.uint8
            )

            image = cv2.imdecode(
                image_bytes,
                cv2.IMREAD_COLOR
            )

            if image is None:

                st.error("Unable to read the uploaded image.")

            else:

                # Decode QR Code
                detector = cv2.QRCodeDetector()

                decoded_text, points, _ = (
                    detector.detectAndDecode(image)
                )

                if decoded_text:

                    # Extract Employee ID
                    if decoded_text.startswith(
                        "OrgSync Employee ID:"
                    ):

                        scanned_emp_id = (
                            decoded_text.split(":", 1)[1]
                            .strip()
                            .upper()
                        )

                    else:

                        scanned_emp_id = decoded_text.strip().upper()

                    st.success("QR Code scanned successfully!")

                    st.write(
                        f"**Scanned Employee ID:** {scanned_emp_id}"
                    )

                    # FIND EMPLOYEE

                    if scanned_emp_id in employee_directory:

                        details = employee_directory[scanned_emp_id]

                        st.divider()

                        st.subheader("✅ Employee Found")

                        employee_photo = load_employee_photo(
                            scanned_emp_id
                        )

                        col1, col2 = st.columns([1, 2])

                        with col1:

                            if employee_photo:

                                st.image(
                                    employee_photo,
                                    width=160
                                )

                            else:

                                st.info("No employee photo available.")

                        with col2:

                            st.markdown(
                                f"""
                                ### {details.get('Name', 'Unknown')}

                                **Employee ID:** {scanned_emp_id}

                                **Department:** {details.get('Department', '')}

                                **Gender:** {details.get('Gender', 'Not specified')}

                                **Salary:** ₹{details.get('Salary', 0):,.2f}

                                **Date of Birth:** {details.get('Dates', ('', ''))[0]}

                                **Joining Date:** {details.get('Dates', ('', ''))[1]}
                                """
                            )

                        log_key = f"last_scanned_{scanned_emp_id}"

                        if st.session_state.get(log_key) != decoded_text:

                            log_activity(
                                st.session_state.username,
                                "Employee QR Code Scanned",
                                f"Scanned employee: "
                                f"{details.get('Name', 'Unknown')} "
                                f"({scanned_emp_id})"
                            )

                            st.session_state[log_key] = decoded_text

                    else:

                        st.error(
                            "No employee found with this Employee ID."
                        )

                else:

                    st.warning(
                        "No QR Code detected. Please upload a clear QR image "
                        "or try capturing it again."
                    )

        except Exception as error:

            st.error(f"QR scanning failed: {error}")

    else:

        st.info(
            "Upload an employee QR code image or use your camera to scan one."
        )



# ==========================================
# QR-BASED EMPLOYEE ATTENDANCE
# ==========================================

elif menu == "📲 QR Attendance":

    st.markdown(
        '<div class="main-title">📲 QR Attendance</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">'
        'Mark employee attendance by scanning their OrgSync QR code.'
        '</div>',
        unsafe_allow_html=True
    )

    if not employee_directory:

        st.info("Please add employees before marking attendance.")

    else:

        # SELECT ATTENDANCE DATE

        st.subheader("📅 Attendance Date")

        attendance_date = st.date_input(
            "Select Attendance Date",
            value=date.today(),
            key="qr_attendance_date"
        )

        date_key = attendance_date.strftime("%Y-%m-%d")

        st.divider()

        # SELECT SCANNING METHOD

        st.subheader("📷 Scan Employee QR Code")

        scan_method = st.radio(
            "Choose Scanning Method",
            ["Upload QR Image", "Use Camera"],
            horizontal=True,
            key="qr_attendance_method"
        )

        qr_file = None

        if scan_method == "Upload QR Image":

            qr_file = st.file_uploader(
                "Upload Employee QR Code",
                type=["png", "jpg", "jpeg"],
                key="qr_attendance_upload"
            )

        else:

            qr_file = st.camera_input(
                "Capture Employee QR Code",
                key="qr_attendance_camera"
            )

        # PROCESS QR CODE

        if qr_file is not None:

            image_bytes = np.frombuffer(
                qr_file.getvalue(),
                dtype=np.uint8
            )

            qr_image = cv2.imdecode(
                image_bytes,
                cv2.IMREAD_COLOR
            )

            if qr_image is None:

                st.error("Unable to read the uploaded image.")

            else:

                detector = cv2.QRCodeDetector()

                decoded_text, points, _ = (
                    detector.detectAndDecode(qr_image)
                )

                if not decoded_text:

                    st.warning("No QR code detected. Please try again.")

                elif not decoded_text.startswith(
                    "OrgSync Employee ID:"
                ):

                    st.error(
                        "This is not a valid OrgSync employee QR code."
                    )

                else:

                    scanned_emp_id = (
                        decoded_text.split(":", 1)[1]
                        .strip()
                        .upper()
                    )

                    employee_lookup = {
                        str(emp_id).strip().upper(): emp_id
                        for emp_id in employee_directory
                    }

                    if scanned_emp_id not in employee_lookup:

                        st.error(
                            "No employee found with this Employee ID."
                        )

                    else:

                        actual_emp_id = employee_lookup[scanned_emp_id]

                        details = employee_directory[actual_emp_id]

                        current_status = attendance_records.get(
                            date_key, {}
                        ).get(actual_emp_id)

                        st.success("Employee identified successfully!")

                        st.divider()

                        st.subheader("👤 Employee Details")

                        col1, col2 = st.columns([1, 2])

                        with col1:

                            employee_photo = load_employee_photo(
                                actual_emp_id
                            )

                            if employee_photo:

                                st.image(
                                    employee_photo,
                                    width=150
                                )

                            else:

                                st.info("No employee photograph available.")

                        with col2:

                            st.markdown(
                                f"""
                                **Name:** {details.get('Name', 'Unknown')}

                                **Employee ID:** {actual_emp_id}

                                **Department:** {details.get('Department', '')}

                                **Current Attendance:** {current_status or 'Not marked'}
                                """
                            )

                        st.divider()

                        # CONFIRM ATTENDANCE

                        st.subheader("✅ Confirm Attendance")

                        if current_status == "Present":

                            st.success(
                                f"{details.get('Name', 'Employee')} "
                                f"is already marked Present for {date_key}."
                            )

                        else:

                            if current_status in ["Absent", "On Leave"]:

                                st.warning(
                                    f"Current status is {current_status}. "
                                    "Confirming will change it to Present."
                                )

                            confirm_attendance = st.checkbox(
                                f"I confirm that "
                                f"{details.get('Name', 'this employee')} "
                                f"is Present on {date_key}.",
                                key=f"confirm_qr_attendance_{actual_emp_id}_{date_key}"
                            )

                            if st.button(
                                "✅ Mark Employee Present",
                                disabled=not confirm_attendance,
                                use_container_width=True
                            ):

                                attendance_records.setdefault(
                                    date_key, {}
                                )[actual_emp_id] = "Present"

                                save_attendance()

                                log_activity(
                                    st.session_state.username,
                                    "QR Attendance Marked",
                                    f"{details.get('Name', 'Unknown')} "
                                    f"({actual_emp_id}) marked Present "
                                    f"for {date_key}"
                                )

                                st.success(
                                    "Attendance marked Present successfully!"
                                )

                                st.rerun()

        st.divider()

        # DAILY ATTENDANCE SUMMARY

        st.subheader("📊 Attendance Summary")

        daily_records = attendance_records.get(date_key, {})

        present_count = sum(
            1 for status in daily_records.values()
            if status == "Present"
        )

        absent_count = sum(
            1 for status in daily_records.values()
            if status == "Absent"
        )

        leave_count = sum(
            1 for status in daily_records.values()
            if status == "On Leave"
        )

        col1, col2, col3 = st.columns(3)

        col1.metric("Present", present_count)
        col2.metric("Absent", absent_count)
        col3.metric("On Leave", leave_count)


        st.divider()

        # QR ATTENDANCE SCAN HISTORY

        st.subheader("📋 QR Attendance Scan History")

        activity_records = load_activity_log()

        qr_attendance_history = []

        for activity in reversed(activity_records):

            if (
                activity.get("Action") == "QR Attendance Marked"
                and date_key in activity.get("Details", "")
            ):

                qr_attendance_history.append({
                    "Employee Details": activity.get("Details", ""),
                    "Marked By": activity.get("Username", "Unknown"),
                    "Date & Time": activity.get("Timestamp", "")
                })

        if qr_attendance_history:

            st.dataframe(
                qr_attendance_history,
                use_container_width=True,
                hide_index=True
            )

            import pandas as pd

            qr_history_df = pd.DataFrame(qr_attendance_history)

            csv_data = qr_history_df.to_csv(
                index=False
            ).encode("utf-8-sig")

            st.download_button(
                label="📥 Download QR Attendance History",
                data=csv_data,
                file_name=f"OrgSync_QR_Attendance_{date_key}.csv",
                mime="text/csv",
                key=f"download_qr_history_{date_key}",
                use_container_width=True
            )

        else:

            st.info(
                "No QR-based attendance records found for this date."
            )


# ==========================================
# DEPARTMENT MANAGEMENT PAGE
# ==========================================

elif menu == "🏢 Department Management":

    st.markdown("## 🏢 Department Management")

    st.write(
        "Create, rename and manage your organization's departments."
    )

    st.divider()

    # --------------------------------------
    # DEPARTMENT SUMMARY
    # --------------------------------------

    department_counts = {}

    for emp_id, details in employee_directory.items():

        dept = details.get("Department", "Not specified")

        department_counts[dept] = (
            department_counts.get(dept, 0) + 1
        )

    col1, col2 = st.columns(2)

    with col1:
        st.metric("Total Departments", len(departments))

    with col2:
        st.metric("Total Employees", len(employee_directory))

    st.divider()

    # --------------------------------------
    # ADD DEPARTMENT
    # --------------------------------------

    st.markdown("### ➕ Add New Department")

    new_department = st.text_input(
        "Enter Department Name",
        placeholder="e.g. Human Resources"
    )

    if st.button("Add Department", use_container_width=True):

        new_department = new_department.strip()

        if not new_department:
            st.warning("Please enter a department name.")

        elif any(
            dept.lower() == new_department.lower()
            for dept in departments
        ):
            st.warning("This department already exists.")

        else:
            departments.append(new_department)
            save_departments()
            log_activity(
                st.session_state.username,
                "Department Added",
                f"New department created: {new_department}"
            )
            st.success(
                f"{new_department} department added successfully!"
            )

            st.rerun()

    st.divider()

    # --------------------------------------
    # RENAME DEPARTMENT
    # --------------------------------------

    st.markdown("### ✏️ Rename Department")

    if departments:

        selected_department = st.selectbox(
            "Select Department to Rename",
            departments,
            key="rename_department_select"
        )

        renamed_department = st.text_input(
            "New Department Name",
            value=selected_department,
            key="renamed_department_input"
        )

        if st.button("Update Department", use_container_width=True):

            renamed_department = renamed_department.strip()

            if not renamed_department:
                st.warning("Department name cannot be empty.")

            elif any(
                dept.lower() == renamed_department.lower()
                and dept != selected_department
                for dept in departments
            ):
                st.warning("This department name already exists.")

            else:

                for details in employee_directory.values():

                    if details.get("Department") == selected_department:
                        details["Department"] = renamed_department

                index = departments.index(selected_department)

                departments[index] = renamed_department

                save_departments()
                save_employees()

                log_activity(
                    st.session_state.username,
                    "Department Renamed",
                    f"Renamed department from {selected_department} "
                    f"to {renamed_department}"
                )

                st.success("Department renamed successfully!")

                st.rerun()

    else:
        st.info("No departments available to rename.")

    st.divider()

    # --------------------------------------
    # DELETE DEPARTMENT
    # --------------------------------------

    st.markdown("### 🗑️ Delete Department")

    if departments:

        department_to_delete = st.selectbox(
            "Select Department to Delete",
            departments,
            key="delete_department_select"
        )

        if st.button(
            "Delete Department",
            use_container_width=True
        ):

            assigned_employees = [
                emp_id
                for emp_id, details in employee_directory.items()
                if details.get("Department") == department_to_delete
            ]

            if assigned_employees:

                st.error(
                    "This department cannot be deleted because "
                    f"{len(assigned_employees)} employee(s) are assigned to it."
                )

            else:

                departments.remove(department_to_delete)

                save_departments()

                log_activity(
                    st.session_state.username,
                    "Department Deleted",
                    f"Deleted department: {department_to_delete}"
                )

                st.success("Department deleted successfully!")

                st.rerun()

    else:
        st.info("No departments available to delete.")

    st.divider()

    # --------------------------------------
    # DEPARTMENT DIRECTORY
    # --------------------------------------

    st.markdown("### 📋 Department Directory")

    if departments:

        department_table = []

        for dept in departments:

            department_table.append({
                "Department": dept,
                "Employee Count": department_counts.get(dept, 0)
            })

        st.dataframe(
            department_table,
            use_container_width=True,
            hide_index=True
        )

    else:
        st.info("No departments have been created yet.")


# ==========================================
# EMPLOYEE ATTENDANCE
# ==========================================

elif menu == "📅 Employee Attendance":

    st.markdown(
        '<div class="main-title">📅 Employee Attendance</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">'
        'Record and manage daily employee attendance.'
        '</div>',
        unsafe_allow_html=True
    )

    if employee_directory:

        # Attendance Date

        attendance_date = st.date_input(
            "Select Attendance Date",
            value=date.today(),
            key="attendance_date"
        )

        date_key = attendance_date.strftime("%Y-%m-%d")

        st.divider()

        # Attendance Marking

        st.subheader("📝 Mark Attendance")

        attendance_status = [
            "Present",
            "Absent",
            "On Leave"
        ]

        with st.form("attendance_form"):

            attendance_entries = {}

            for emp_id, details in employee_directory.items():

                col1, col2 = st.columns([3, 2])

                with col1:
                    st.write(
                        f"**{details.get('Name', 'Unknown')}**"
                    )
                    st.caption(f"Employee ID: {emp_id}")

                with col2:

                    previous_status = attendance_records.get(
                        date_key, {}
                    ).get(emp_id, "Present")

                    attendance_entries[emp_id] = st.selectbox(
                        "Status",
                        attendance_status,
                        index=attendance_status.index(previous_status)
                        if previous_status in attendance_status else 0,
                        key=f"attendance_{date_key}_{emp_id}"
                    )

            submitted = st.form_submit_button(
                "💾 Save Attendance",
                use_container_width=True
            )

            if submitted:

                attendance_records[date_key] = attendance_entries

                save_attendance()

                log_activity(
                    st.session_state.username,
                    "Attendance Updated",
                    f"Attendance saved for {date_key}"
                )

                st.success("Attendance saved successfully!")
                st.rerun()

        st.divider()

        # Attendance Summary

        st.subheader("📊 Daily Attendance Summary")

        daily_records = attendance_records.get(date_key, {})

        present_count = sum(
            1 for status in daily_records.values()
            if status == "Present"
        )

        absent_count = sum(
            1 for status in daily_records.values()
            if status == "Absent"
        )

        leave_count = sum(
            1 for status in daily_records.values()
            if status == "On Leave"
        )

        col1, col2, col3, col4 = st.columns(4)

        col1.metric("Total Employees", len(employee_directory))
        col2.metric("Present", present_count)
        col3.metric("Absent", absent_count)
        col4.metric("On Leave", leave_count)

        st.divider()

        # Attendance Records

        st.subheader("📋 Attendance Records")

        if daily_records:

            attendance_table = []

            for emp_id, status in daily_records.items():

                if emp_id in employee_directory:

                    attendance_table.append({
                        "Employee ID": emp_id,
                        "Employee Name": employee_directory[emp_id].get(
                            "Name", "Unknown"
                        ),
                        "Department": employee_directory[emp_id].get(
                            "Department", "Not specified"
                        ),
                        "Status": status
                    })

            st.dataframe(
                attendance_table,
                use_container_width=True,
                hide_index=True
            )

        else:

            st.info(
                "No attendance has been recorded for this date yet."
            )


        st.divider()


        # ======================================
        # MONTHLY ATTENDANCE REPORT
        # ======================================

        st.subheader("📊 Monthly Attendance Report")

        report_month = st.date_input(
            "Select Month",
            value=date.today(),
            key="monthly_report_month"
        )

        monthly_summary = []

        for emp_id, details in employee_directory.items():
            present_days = 0
            absent_days = 0
            leave_days = 0

            for recorded_date, records in attendance_records.items():
                try:
                    record_date = datetime.strptime(
                        recorded_date, "%Y-%m-%d"
                    ).date()
                except ValueError:
                    continue

                if (
                    record_date.year == report_month.year
                    and record_date.month == report_month.month
                ):
                    status = records.get(emp_id)

                    if status == "Present":
                        present_days += 1
                    elif status == "Absent":
                        absent_days += 1
                    elif status == "On Leave":
                        leave_days += 1

            recorded_days = present_days + absent_days

            attendance_percentage = (
                (present_days / recorded_days) * 100
                if recorded_days > 0 else 0
            )

            monthly_summary.append({
                "Employee ID": emp_id,
                "Employee Name": details.get("Name", "Unknown"),
                "Department": details.get("Department", "Not specified"),
                "Present": present_days,
                "Absent": absent_days,
                "On Leave": leave_days,
                "Attendance %": f"{attendance_percentage:.2f}%"
            })

        st.caption(
            f"Report for {report_month.strftime('%B %Y')}"
        )

        st.dataframe(
            monthly_summary,
            use_container_width=True,
            hide_index=True
        )

        st.info(
            "Attendance percentage = Present days ÷ "
            "(Present days + Absent days) × 100. "
            "On Leave days are excluded."
        )

        st.divider()

        # ======================================
        # EMPLOYEE ATTENDANCE HISTORY
        # ======================================

        st.subheader("👤 Employee Attendance History")

        selected_employee = st.selectbox(
            "Select Employee",
            list(employee_directory.keys()),
            format_func=lambda emp_id: (
                f"{employee_directory[emp_id]['Name']} ({emp_id})"
            ),
            key="attendance_history_employee"
        )

        employee_history = []

        for recorded_date, records in attendance_records.items():
            if selected_employee in records:
                employee_history.append({
                    "Date": recorded_date,
                    "Status": records[selected_employee]
                })

        employee_history.sort(
            key=lambda item: item["Date"],
            reverse=True
        )

        if employee_history:
            st.dataframe(
                employee_history,
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info("No attendance history found for this employee.")

        st.divider()

        # ======================================
        # DOWNLOAD ATTENDANCE REPORT
        # ======================================

        st.subheader("📥 Download Attendance Report")

        if attendance_records:
            report_data = []

            for recorded_date, records in attendance_records.items():
                for emp_id, status in records.items():
                    if emp_id in employee_directory:
                        report_data.append({
                            "Date": recorded_date,
                            "Employee ID": emp_id,
                            "Employee Name": employee_directory[emp_id].get(
                                "Name", "Unknown"
                            ),
                            "Department": employee_directory[emp_id].get(
                                "Department", "Not specified"
                            ),
                            "Status": status
                        })

            if report_data:
                import pandas as pd

                attendance_df = pd.DataFrame(report_data)

                st.dataframe(
                    attendance_df,
                    use_container_width=True,
                    hide_index=True
                )

                csv_data = attendance_df.to_csv(
                    index=False
                ).encode("utf-8")

                st.download_button(
                    label="📥 Download Attendance CSV",
                    data=csv_data,
                    file_name="OrgSync_Attendance_Report.csv",
                    mime="text/csv",
                    use_container_width=True
                )
            else:
                st.info("No attendance records available.")
        else:
            st.info("No attendance records available to download.")

            
# ==========================================
# LEAVE MANAGEMENT
# ==========================================

elif menu == "📝 Leave Management":

    st.title("📝 Leave Management")
    st.caption("Apply for leave and manage employee leave requests.")

    total_leaves = len(leave_records)

    pending_leaves = sum(
        1 for leave in leave_records
        if leave.get("Status", "Pending") == "Pending"
    )

    approved_leaves = sum(
        1 for leave in leave_records
        if leave.get("Status") == "Approved"
    )

    rejected_leaves = sum(
        1 for leave in leave_records
        if leave.get("Status") == "Rejected"
    )

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Total Applications", total_leaves)
    col2.metric("Pending", pending_leaves)
    col3.metric("Approved", approved_leaves)
    col4.metric("Rejected", rejected_leaves)

    st.divider()

    if not employee_directory:
        st.warning("Please add employees before managing leave requests.")

    else:

        st.subheader("➕ Apply for Leave")

        with st.form("leave_application_form"):

            selected_employee = st.selectbox(
                "Select Employee",
                list(employee_directory.keys()),
                format_func=lambda emp_id: (
                    f"{employee_directory[emp_id]['Name']} ({emp_id})"
                )
            )

            leave_type = st.selectbox(
                "Leave Type",
                [
                    "Casual Leave",
                    "Sick Leave",
                    "Earned Leave",
                    "Emergency Leave",
                    "Other"
                ]
            )

            col1, col2 = st.columns(2)

            with col1:
                start_date = st.date_input(
                    "From Date",
                    value=date.today(),
                    key="leave_start_date"
                )

            with col2:
                end_date = st.date_input(
                    "To Date",
                    value=date.today(),
                    key="leave_end_date"
                )

            reason = st.text_area(
                "Reason for Leave",
                placeholder="Enter the reason for leave..."
            )

            submit_leave = st.form_submit_button(
                "Submit Leave Application",
                use_container_width=True
            )

            if submit_leave:
                if end_date < start_date:
                    st.error("End date cannot be earlier than start date.")

            elif not reason.strip():
                st.error("Please enter a reason for leave.")

            else:
                overlapping_leave = False

                for leave in leave_records:
                    if (
                        leave.get("Employee ID") == selected_employee
                        and leave.get("Status", "Pending")
                        in ["Pending", "Approved"]
                    ):
                        existing_start = datetime.strptime(
                            leave["From Date"], "%Y-%m-%d"
                        ).date()

                        existing_end = datetime.strptime(
                            leave["To Date"], "%Y-%m-%d"
                        ).date()

                        if start_date <= existing_end and end_date >= existing_start:
                            overlapping_leave = True
                            break

                if overlapping_leave:
                    st.error(
                        "This employee already has a pending or "
                        "approved leave application for these dates."
                    )

                else:
                    leave_application = {
                        "Employee ID": selected_employee,
                        "Employee Name": employee_directory[
                            selected_employee
                        ].get("Name", "Unknown"),
                        "Department": employee_directory[
                            selected_employee
                        ].get("Department", "Not specified"),
                        "Leave Type": leave_type,
                        "From Date": str(start_date),
                        "To Date": str(end_date),
                        "Reason": reason.strip(),
                        "Status": "Pending",
                        "Applied On": datetime.now().strftime(
                            "%d-%m-%Y %I:%M %p"
                        )
                    }

                    leave_records.append(leave_application)
                    save_leaves()

                    log_activity(
                        st.session_state.username,
                        "Leave Application Submitted",
                        f"{employee_directory[selected_employee].get('Name', 'Unknown')} "
                        f"({selected_employee}) - {leave_type}"
                    )

                    st.success(
                        "Leave application submitted successfully!"
                    )
                    st.rerun()

        st.divider()

        st.subheader("📋 Leave Applications")

        leave_filter = st.selectbox(
            "Filter Leave Applications",
            ["All", "Pending", "Approved", "Rejected"],
            key="leave_status_filter"
        )

        search_leave = st.text_input(
            "🔍 Search Leave Applications",
            placeholder="Enter employee name or ID..."
        ).strip().lower()
        
        if leave_records:

            filtered_leaves = [
                (index, leave)
                for index, leave in enumerate(leave_records)
                if (
                    leave_filter == "All"
                    or leave.get("Status", "Pending") == leave_filter
                )
                and (
                    search_leave in leave.get("Employee Name", "").lower()
                    or search_leave in leave.get("Employee ID", "").lower()
                )
            ]

            for index, leave in filtered_leaves:

                with st.expander(
                    f"{leave.get('Employee Name', 'Unknown')} — "
                    f"{leave.get('Leave Type', 'Leave')} "
                    f"({leave.get('Status', 'Pending')})"
                ):

                    st.write(
                        f"**Employee ID:** {leave.get('Employee ID', '')}"
                    )

                    st.write(
                        f"**Department:** {leave.get('Department', '')}"
                    )

                    st.write(
                        f"**Leave Period:** {leave.get('From Date', '')} "
                        f"to {leave.get('To Date', '')}"
                    )

                    try:
                        leave_start = datetime.strptime(
                            leave.get("From Date", ""),
                            "%Y-%m-%d"
                        ).date()

                        leave_end = datetime.strptime(
                            leave.get("To Date", ""),
                            "%Y-%m-%d"
                        ).date()

                        leave_days = (leave_end - leave_start).days + 1

                        st.write(
                            f"**Leave Duration:** {leave_days} day(s)"
                        )

                    except ValueError:
                        st.write("**Leave Duration:** Not available")

                    st.write(
                        f"**Reason:** {leave.get('Reason', '')}"
                    )

                    st.write(
                        f"**Applied On:** {leave.get('Applied On', '')}"
                    )

                    st.write(
                        f"**Current Status:** {leave.get('Status', 'Pending')}"
                    )

                    if leave.get("Status", "Pending") == "Pending":

                        col1, col2 = st.columns(2)

                        with col1:
                            if st.button(
                                "✅ Approve",
                                key=f"approve_leave_{index}",
                                use_container_width=True
                            ):
                                leave_records[index]["Status"] = "Approved"
                                save_leaves()
                                log_activity(
                                    st.session_state.username,
                                    "Leave Application Approved",
                                    f"{employee_directory[selected_employee].get('Name', 'Unknown')} "
                                    f"({selected_employee}) - {leave_type}"
                                )
                                st.rerun()

                        with col2:
                            if st.button(
                                "❌ Reject",
                                key=f"reject_leave_{index}",
                                use_container_width=True
                            ):
                                leave_records[index]["Status"] = "Rejected"
                                save_leaves()
                                log_activity(
                                    st.session_state.username,
                                    "Leave Rejected",
                                    f"{leave.get('Employee Name', 'Unknown')} "
                                    f"({leave.get('Employee ID', '')})"
                                )
                                st.rerun()

                    else:
                        st.info(
                            f"This application has been "
                            f"{leave.get('Status')}."
                        )
                    if st.button(
                        "🗑️ Delete Application",
                        key=f"delete_leave_{index}",
                        use_container_width=True
                    ):
                        st.session_state[
                            f"confirm_delete_leave_{index}"
                        ] = True

                    if st.session_state.get(
                        f"confirm_delete_leave_{index}", False
                    ):
                        st.warning(
                            "Are you sure you want to delete this "
                            "leave application?"
                        )

                        confirm_col1, confirm_col2 = st.columns(2)

                        with confirm_col1:
                            if st.button(
                                "Yes, Delete",
                                key=f"confirm_yes_{index}",
                                use_container_width=True
                            ):
                                leave_records.pop(index)
                                save_leaves()

                                st.session_state.pop(
                                    f"confirm_delete_leave_{index}",
                                    None
                                )

                                st.success(
                                    "Leave application deleted!"
                                )
                                st.rerun()

                        with confirm_col2:
                            if st.button(
                                "Cancel",
                                key=f"confirm_no_{index}",
                                use_container_width=True
                            ):
                                st.session_state.pop(
                                    f"confirm_delete_leave_{index}",
                                    None
                                )
                                st.rerun()


# ==========================================
# SALARY MANAGEMENT
# ==========================================

elif menu == "💰 Salary Management":

    st.markdown(
        '<div class="main-title">💰 Salary Management</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">'
        'Manage employee salaries and monthly payroll records.'
        '</div>',
        unsafe_allow_html=True
    )

    if not employee_directory:
        st.warning("Please add employees before managing salaries.")

    else:
        st.subheader("📋 Employee Salary Records")

        st.subheader("➕ Add Employee Salary")

        with st.form("salary_form"):

            selected_employee = st.selectbox(
                "Select Employee",
                list(employee_directory.keys()),
                format_func=lambda emp_id: (
                    f"{employee_directory[emp_id]['Name']} ({emp_id})"
                )
            )

            col1, col2 = st.columns(2)

            with col1:
                basic_salary = st.number_input(
                    "Basic Salary (₹)",
                    min_value=0.0,
                    step=1000.0
                )

                hra = st.number_input(
                    "House Rent Allowance (₹)",
                    min_value=0.0,
                    step=500.0
                )

                medical_allowance = st.number_input(
                    "Medical Allowance (₹)",
                    min_value=0.0,
                    step=500.0
                )

            with col2:
                travel_allowance = st.number_input(
                    "Travel Allowance (₹)",
                    min_value=0.0,
                    step=500.0
                )

                other_allowance = st.number_input(
                    "Other Allowances (₹)",
                    min_value=0.0,
                    step=500.0
                )

                deductions = st.number_input(
                    "Deductions (₹)",
                    min_value=0.0,
                    step=500.0
                )

            salary_month = st.date_input(
                "Salary Month",
                value=date.today(),
                key="salary_month"
            )

            submit_salary = st.form_submit_button(
                "💾 Save Salary Details",
                use_container_width=True
            )


            if submit_salary:

                # Get employee joining date
                joining_date = employee_directory[
                    selected_employee
                ].get("Dates", ("", ""))[1]

                # Convert joining date into a date object
                if isinstance(joining_date, str):
                    parsed_joining_date = None

                    for date_format in (
                        "%Y-%m-%d",
                        "%d-%m-%Y",
                        "%d/%m/%Y",
                        "%d-%m-%y"
                    ):
                        try:
                            parsed_joining_date = datetime.strptime(
                                joining_date, date_format
                            ).date()
                            break
                        except ValueError:
                            continue

                    joining_date = parsed_joining_date

                if not isinstance(joining_date, date):
                    st.error(
                        "Unable to read this employee's joining date. "
                        "Please check the employee record."
                    )

                elif (
                    salary_month.year,
                    salary_month.month
                ) < (
                    joining_date.year,
                    joining_date.month
                ):
                    st.error(
                        f"Salary cannot be saved before the employee's "
                        f"joining month ({joining_date.strftime('%B %Y')})."
                    )

                else:

                    if selected_employee not in salary_records:
                        salary_records[selected_employee] = {}

                    month_key = salary_month.strftime("%Y-%m")

                    gross_salary = (
                        basic_salary
                        + hra
                        + medical_allowance
                        + travel_allowance
                        + other_allowance
                    )

                    net_salary = gross_salary - deductions

                    salary_records[selected_employee][month_key] = {
                        "Basic Salary": basic_salary,
                        "HRA": hra,
                        "Medical Allowance": medical_allowance,
                        "Travel Allowance": travel_allowance,
                        "Other Allowance": other_allowance,
                        "Deductions": deductions,
                        "Gross Salary": gross_salary,
                        "Net Salary": net_salary
                    }

                    employee_directory[selected_employee]["Salary"] = net_salary

                    st.session_state.salary_records = salary_records

                    save_salaries()
                    save_employees()

                    log_activity(
                        st.session_state.username,
                        "Salary Updated",
                        f"Updated salary for "
                        f"{employee_directory[selected_employee]['Name']} "
                        f"({selected_employee}) - {month_key}"
                    )

                    st.success("Salary details saved successfully!")
                    st.rerun()

        st.divider()

        # Remove salary records of employees already deleted
        valid_employee_ids = set(employee_directory.keys())

        salary_records = {
            emp_id: records
            for emp_id, records in salary_records.items()
            if emp_id in valid_employee_ids
        }

        # Update session state and save cleaned records
        st.session_state.salary_records = salary_records

        # Remove salary records before employee joining month
        for emp_id in list(salary_records.keys()):

            if emp_id not in employee_directory:
                del salary_records[emp_id]
                continue

            joining_date = employee_directory[
                emp_id
            ].get("Dates", ("", ""))[1]

            if isinstance(joining_date, str):
                try:
                    joining_date = date.fromisoformat(joining_date)
                except ValueError:
                    try:
                        joining_date = datetime.strptime(
                            joining_date, "%d-%m-%Y"
                        ).date()
                    except ValueError:
                        continue

            if isinstance(joining_date, date):

                invalid_months = [
                    month
                    for month in salary_records[emp_id]
                    if month < joining_date.strftime("%Y-%m")
                ]

                for month in invalid_months:
                    del salary_records[emp_id][month]

                if not salary_records[emp_id]:
                    del salary_records[emp_id]

        st.session_state.salary_records = salary_records
        save_salaries()

        st.subheader("📋 Saved Salary Records")

        # Keep only records belonging to existing employees
        salary_records = {
            emp_id: monthly_records
            for emp_id, monthly_records in salary_records.items()
            if emp_id in employee_directory
        }

        st.session_state.salary_records = salary_records
        save_salaries()

        if salary_records:

            for emp_id, monthly_records in salary_records.items():

                employee_name = employee_directory[
                    emp_id
                ].get("Name", "Unknown")

                with st.expander(
                    f"{employee_name} ({emp_id})"
                ):

                    salary_table = []

                    for month, details in sorted(
                        monthly_records.items(),
                        reverse=True
                    ):

                        salary_table.append({
                            "Month": month,
                            "Basic Salary": f"₹{details.get('Basic Salary', 0):,.2f}",
                            "Allowances": f"₹{details.get('Gross Salary', 0) - details.get('Basic Salary', 0):,.2f}",
                            "Deductions": f"₹{details.get('Deductions', 0):,.2f}",
                            "Net Salary": f"₹{details.get('Net Salary', 0):,.2f}"
                        })

                    st.dataframe(
                        salary_table,
                        use_container_width=True,
                        hide_index=True
                    )

        else:
            st.info("No salary records have been saved yet.")


elif menu == "📊 Excel Export":

    st.markdown(
        '<div class="main-title">📊 Excel Export</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">'
        'Export all OrgSync records into a single Excel workbook.'
        '</div>',
        unsafe_allow_html=True
    )

    import pandas as pd

    excel_buffer = BytesIO()

    # Employee Records
    employee_rows = []

    for emp_id, details in employee_directory.items():

        dates = details.get("Dates", ("", ""))

        employee_rows.append({
            "Employee ID": emp_id,
            "Name": details.get("Name", ""),
            "Department": details.get("Department", ""),
            "Gender": details.get("Gender", "Not specified"),
            "Salary": details.get("Salary", 0),
            "Date of Birth": dates[0] if len(dates) > 0 else "",
            "Joining Date": dates[1] if len(dates) > 1 else ""
        })

    # Department Records
    department_rows = [
        {"Department": department}
        for department in departments
    ]

    # Attendance Records
    attendance_rows = []

    for attendance_date, records in attendance_records.items():

        for emp_id, status in records.items():

            attendance_rows.append({
                "Date": attendance_date,
                "Employee ID": emp_id,
                "Employee Name": employee_directory.get(
                    emp_id, {}
                ).get("Name", "Unknown"),
                "Status": status
            })

    # Leave Records
    leave_rows = []

    for leave in leave_records:

        leave_rows.append(leave.copy())

    # Salary Records
    salary_rows = []

    for emp_id, monthly_records in salary_records.items():

        for month, details in monthly_records.items():

            salary_rows.append({
                "Employee ID": emp_id,
                "Employee Name": employee_directory.get(
                    emp_id, {}
                ).get("Name", "Unknown"),
                "Month": month,
                **details
            })

    # Create Excel Workbook
    with pd.ExcelWriter(
        excel_buffer,
        engine="openpyxl"
    ) as writer:

        pd.DataFrame(employee_rows).to_excel(
            writer,
            sheet_name="Employees",
            index=False
        )

        pd.DataFrame(department_rows).to_excel(
            writer,
            sheet_name="Departments",
            index=False
        )

        pd.DataFrame(attendance_rows).to_excel(
            writer,
            sheet_name="Attendance",
            index=False
        )

        pd.DataFrame(leave_rows).to_excel(
            writer,
            sheet_name="Leave Records",
            index=False
        )

        pd.DataFrame(salary_rows).to_excel(
            writer,
            sheet_name="Salary Records",
            index=False
        )

    excel_buffer.seek(0)

    st.divider()

    st.subheader("📊 Export Summary")

    col1, col2, col3 = st.columns(3)

    col1.metric("Employees", len(employee_rows))
    col2.metric("Attendance Records", len(attendance_rows))
    col3.metric("Salary Records", len(salary_rows))

    st.success("Your Excel workbook is ready!")

    st.download_button(
        label="📥 Download OrgSync Excel Report",
        data=excel_buffer,
        file_name="OrgSync_Complete_Report.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True
    )


# ==========================================
# IMPORT EMPLOYEES
# ==========================================

elif menu == "📤 Import Employees":

    import pandas as pd

    st.markdown(
        '<div class="main-title">📤 Import Employees</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">'
        'Import multiple employee records using an Excel spreadsheet.'
        '</div>',
        unsafe_allow_html=True
    )

    # DOWNLOAD EXCEL TEMPLATE

    st.subheader("📋 Excel Import Template")

    template_buffer = BytesIO()

    template_columns = [
        "Employee ID",
        "Name",
        "Department",
        "Gender",
        "Salary",
        "Date of Birth",
        "Joining Date"
    ]

    with pd.ExcelWriter(
        template_buffer,
        engine="openpyxl"
    ) as writer:

        pd.DataFrame(
            columns=template_columns
        ).to_excel(
            writer,
            sheet_name="Employees",
            index=False
        )

    template_buffer.seek(0)

    st.download_button(
        label="📥 Download Excel Template",
        data=template_buffer,
        file_name="OrgSync_Import_Template.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True
    )

    st.caption(
        "Employee ID can be left blank. OrgSync will generate it automatically. "
        "Department names must already exist in OrgSync."
    )

    st.divider()

    # UPLOAD EXCEL FILE

    st.subheader("📤 Upload Employee Excel File")

    uploaded_file = st.file_uploader(
        "Choose an Excel file",
        type=["xlsx"],
        key="employee_import_file"
    )

    if uploaded_file is not None:

        try:

            import_df = pd.read_excel(
                uploaded_file,
                engine="openpyxl"
            )

            import_df.columns = [
                str(column).strip()
                for column in import_df.columns
            ]

            import_df = import_df.dropna(how="all")

            required_columns = [
                "Name",
                "Department",
                "Salary",
                "Date of Birth",
                "Joining Date"
            ]

            missing_columns = [
                column
                for column in required_columns
                if column not in import_df.columns
            ]

            if missing_columns:

                st.error(
                    "Missing required columns: "
                    + ", ".join(missing_columns)
                )

            elif import_df.empty:

                st.warning("The uploaded Excel file contains no records.")

            else:

                st.subheader("👀 Import Preview")

                st.dataframe(
                    import_df.head(10),
                    use_container_width=True,
                    hide_index=True
                )

                st.caption(
                    f"Total rows found: {len(import_df)}"
                )

                def parse_import_date(value):

                    if pd.isna(value):
                        return None

                    if isinstance(value, (datetime, date, pd.Timestamp)):
                        return value.date() if isinstance(
                            value, (datetime, pd.Timestamp)
                        ) else value

                    value = str(value).strip()

                    for date_format in (
                        "%d-%m-%Y",
                        "%Y-%m-%d",
                        "%d/%m/%Y"
                    ):

                        try:
                            return datetime.strptime(
                                value,
                                date_format
                            ).date()

                        except ValueError:
                            continue

                    return None

                st.divider()

                # IMPORT EMPLOYEES

                if st.button(
                    "📤 Import Employees",
                    use_container_width=True
                ):

                    valid_employees = {}
                    skipped_rows = []

                    used_ids = {
                        str(emp_id).upper()
                        for emp_id in employee_directory
                    }

                    # Find highest existing employee number

                    highest_id = 100

                    for existing_id in employee_directory:

                        existing_id = str(existing_id).upper()

                        if (
                            existing_id.startswith("EMP")
                            and existing_id[3:].isdigit()
                        ):
                            highest_id = max(
                                highest_id,
                                int(existing_id[3:])
                            )

                        elif existing_id.isdigit():
                            highest_id = max(
                                highest_id,
                                int(existing_id)
                            )

                    department_lookup = {
                        department.strip().lower(): department
                        for department in departments
                    }

                    for row_number, (_, row) in enumerate(
                        import_df.iterrows(),
                        start=2
                    ):

                        errors = []

                        # EMPLOYEE NAME

                        name_value = row.get("Name")

                        name = (
                            str(name_value).strip()
                            if pd.notna(name_value)
                            else ""
                        )

                        if not name:
                            errors.append("Employee name is missing")

                        # DEPARTMENT

                        department_value = row.get("Department")

                        department_name = (
                            str(department_value).strip()
                            if pd.notna(department_value)
                            else ""
                        )

                        department = department_lookup.get(
                            department_name.lower()
                        )

                        if not department_name:
                            errors.append("Department is missing")

                        elif department is None:
                            errors.append(
                                f"Department '{department_name}' does not exist"
                            )

                        # GENDER

                        gender_value = row.get("Gender", "Not specified")

                        gender = (
                            str(gender_value).strip()
                            if pd.notna(gender_value)
                            else "Not specified"
                        )

                        if not gender:
                            gender = "Not specified"

                        allowed_genders = [
                            "Male",
                            "Female",
                            "Other",
                            "Prefer not to say",
                            "Not specified"
                        ]

                        if gender not in allowed_genders:
                            errors.append("Invalid gender")

                        # SALARY

                        salary_value = row.get("Salary")

                        try:

                            salary = float(
                                str(salary_value)
                                .replace("₹", "")
                                .replace(",", "")
                                .strip()
                            )

                            if not salary > 0:
                                errors.append(
                                    "Salary must be greater than zero"
                                )

                        except (ValueError, TypeError):
                            salary = 0
                            errors.append("Invalid salary")

                        # DATES

                        dob = parse_import_date(
                            row.get("Date of Birth")
                        )

                        joining_date = parse_import_date(
                            row.get("Joining Date")
                        )

                        if dob is None:
                            errors.append("Invalid date of birth")

                        if joining_date is None:
                            errors.append("Invalid joining date")

                        if (
                            dob is not None
                            and joining_date is not None
                            and joining_date < dob
                        ):
                            errors.append(
                                "Joining date cannot be before date of birth"
                            )

                        # EMPLOYEE ID

                        raw_id = row.get("Employee ID")

                        if (
                            raw_id is None
                            or pd.isna(raw_id)
                            or str(raw_id).strip() == ""
                        ):

                            while True:

                                highest_id += 1
                                emp_id = f"EMP{highest_id}"

                                if emp_id.upper() not in used_ids:
                                    break

                        else:

                            if (
                                isinstance(raw_id, (int, float))
                                and float(raw_id).is_integer()
                            ):
                                emp_id = str(int(raw_id))
                            else:
                                emp_id = str(raw_id).strip().upper()

                        if emp_id.upper() in used_ids:
                            errors.append(
                                f"Duplicate Employee ID: {emp_id}"
                            )

                        # SKIP INVALID ROWS

                        if errors:

                            skipped_rows.append({
                                "Excel Row": row_number,
                                "Employee Name": name or "Unknown",
                                "Reason": "; ".join(errors)
                            })

                            continue

                        # PREPARE VALID EMPLOYEE

                        valid_employees[emp_id] = {
                            "Name": name,
                            "Department": department,
                            "Gender": gender,
                            "Salary": salary,
                            "Dates": (
                                dob.strftime("%d-%m-%Y"),
                                joining_date.strftime("%d-%m-%Y")
                            )
                        }

                        used_ids.add(emp_id.upper())

                    # SAVE VALID RECORDS

                    if valid_employees:

                        employee_directory.update(valid_employees)

                        save_employees()

                        log_activity(
                            st.session_state.username,
                            "Bulk Employee Import",
                            f"Imported {len(valid_employees)} employee records"
                        )

                        st.success(
                            f"{len(valid_employees)} employee(s) "
                            "imported successfully!"
                        )

                    else:

                        st.warning(
                            "No employee records were imported."
                        )

                    # IMPORT SUMMARY

                    st.divider()

                    st.subheader("📊 Import Summary")

                    col1, col2 = st.columns(2)

                    col1.metric(
                        "Successfully Imported",
                        len(valid_employees)
                    )

                    col2.metric(
                        "Skipped Rows",
                        len(skipped_rows)
                    )

                    if skipped_rows:

                        st.subheader("⚠️ Skipped Records")

                        st.dataframe(
                            skipped_rows,
                            use_container_width=True,
                            hide_index=True
                        )

                    else:

                        st.success(
                            "All employee records were imported successfully!"
                        )

        except Exception as error:

            st.error(
                f"Unable to read the Excel file: {error}"
            )


# ==========================================
# ACTIVITY LOG
# ==========================================

elif menu == "🕒 Activity Log":

    st.markdown(
        '<div class="main-title">🕒 Activity Log</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">'
        'Monitor and review all administrator activities in OrgSync.'
        '</div>',
        unsafe_allow_html=True
    )

    activity_log = load_activity_log()

    if activity_log:

        today = datetime.now().strftime("%d-%m-%Y")

        total_activities = len(activity_log)

        today_activities = sum(
            1 for activity in activity_log
            if activity.get("Timestamp", "").startswith(today)
        )

        total_users = len(set(
            activity.get("Username", "Unknown")
            for activity in activity_log
        ))

        # ACTIVITY SUMMARY

        col1, col2, col3 = st.columns(3)

        col1.metric("Total Activities", total_activities)
        col2.metric("Today's Activities", today_activities)
        col3.metric("Active Users", total_users)

        st.divider()

        # SEARCH AND FILTERS

        st.subheader("🔍 Search and Filter Activities")

        action_options = sorted(set(
            activity.get("Action", "Unknown")
            for activity in activity_log
        ))

        col1, col2 = st.columns(2)

        with col1:

            selected_action = st.selectbox(
                "Filter by Activity",
                ["All"] + action_options,
                key="activity_action_filter"
            )

        with col2:

            search_activity = st.text_input(
                "Search Activities",
                placeholder="Search username, action or details...",
                key="activity_search"
            ).strip().lower()

        # FILTER ACTIVITY RECORDS

        filtered_activities = []

        for activity in reversed(activity_log):

            if (
                selected_action != "All"
                and activity.get("Action") != selected_action
            ):
                continue

            searchable_text = " ".join([
                str(activity.get("Username", "")),
                str(activity.get("Action", "")),
                str(activity.get("Details", "")),
                str(activity.get("Timestamp", ""))
            ]).lower()

            if search_activity and search_activity not in searchable_text:
                continue

            filtered_activities.append({
                "Username": activity.get("Username", "Unknown"),
                "Activity": activity.get("Action", "Unknown"),
                "Details": activity.get("Details", ""),
                "Date & Time": activity.get("Timestamp", "")
            })

        st.divider()

        # ACTIVITY RECORDS

        st.subheader("📋 Activity Records")

        st.caption(
            f"Showing {len(filtered_activities)} "
            f"of {total_activities} activity records."
        )

        if filtered_activities:

            st.dataframe(
                filtered_activities,
                use_container_width=True,
                hide_index=True
            )

            import pandas as pd

            activity_df = pd.DataFrame(filtered_activities)

            csv_data = activity_df.to_csv(
                index=False
            ).encode("utf-8-sig")

            st.download_button(
                label="📥 Download Activity Log (CSV)",
                data=csv_data,
                file_name="OrgSync_Activity_Log.csv",
                mime="text/csv",
                use_container_width=True
            )

        else:

            st.info("No matching activity records found.")

    else:

        st.info(
            "No activity records available yet. "
            "Activities will appear here as you use OrgSync."
        )



    st.divider()

    st.subheader("⚙️ Activity Log Management")

    if activity_log:

        if st.button(
            "🗑️ Clear Activity Log",
            use_container_width=True
        ):
            st.session_state.confirm_clear_activity_log = True
            st.rerun()

        if st.session_state.get("confirm_clear_activity_log", False):

            st.warning(
                "Are you sure you want to clear all activity records?"
            )

            col1, col2 = st.columns(2)

            with col1:
                if st.button(
                    "Yes, Clear Log",
                    key="confirm_clear_activity_log",
                    use_container_width=True
                ):

                    save_activity_log([])

                    log_activity(
                        st.session_state.username,
                        "Activity Log Cleared",
                        "Administrator cleared previous activity records"
                    )

                    st.session_state.confirm_clear_activity_log = False

                    st.success("Activity log cleared successfully!")
                    st.rerun()

            with col2:
                if st.button(
                    "Cancel",
                    key="cancel_clear_activity_log",
                    use_container_width=True
                ):
                    st.session_state.confirm_clear_activity_log = False
                    st.rerun()

    else:
        st.info("There are no activity records to clear.")


# ==========================================
# BACKUP & RESTORE
# ==========================================

elif menu == "💾 Backup & Restore":

    st.markdown(
        '<div class="main-title">💾 Backup & Restore</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">'
        'Protect your OrgSync data with backups and restore options.'
        '</div>',
        unsafe_allow_html=True
    )

    st.subheader("📥 Download Backup")

    st.write(
        "Download a ZIP file containing your employee, "
        "department, attendance, leave, salary, user and activity records."
    )

    backup_file = create_backup()

    st.download_button(
        label="📦 Download Complete OrgSync Backup",
        data=backup_file,
        file_name=f"OrgSync_Backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip",
        mime="application/zip",
        use_container_width=True
    )

    st.divider()

    if st.button(
        "💾 Save Backup Copy to Project Folder",
        use_container_width=True
    ):

        try:
            saved_backup = save_backup_copy()

            st.success(
                f"Backup saved successfully: {saved_backup.name}"
            )

        except OSError as error:
            st.error(f"Unable to save backup: {error}")

    st.info(
        "Keep your downloaded backup in a safe location. "
        "It contains your organization's records and administrator data."
    )

    st.divider()

    st.subheader("📤 Restore Backup")

    st.warning(
        "Restoring a backup will replace your current OrgSync records. "
        "Download a backup of your current data before proceeding."
    )

    uploaded_backup = st.file_uploader(
        "Upload an OrgSync Backup ZIP file",
        type=["zip"],
        key="orgsync_backup_upload"
    )

    if uploaded_backup is not None:

        st.write(f"Selected file: **{uploaded_backup.name}**")

        confirm_restore = st.checkbox(
            "I understand that restoring will replace my current records.",
            key="confirm_restore_backup"
        )

        if st.button(
            "🔄 Restore Backup",
            disabled=not confirm_restore,
            use_container_width=True
        ):

            try:

                # Create a safety backup before restoring
                saved_backup = save_backup_copy()

                # Restore the uploaded backup
                restore_backup(uploaded_backup)

                log_activity(
                    st.session_state.username,
                    "Backup Restored",
                    f"Restored backup: {uploaded_backup.name}"
                )

                st.success(
                    "OrgSync backup restored successfully! "
                    f"Previous data saved as: {saved_backup.name}"
                )

                st.rerun()

            except (ValueError, OSError) as error:
                st.error(f"Backup restoration failed: {error}")

  
    st.divider()

    st.subheader("🗂️ Backup History")

    if BACKUP_DIR.exists():

        backup_history = sorted(
            BACKUP_DIR.glob("OrgSync_Backup_*.zip"),
            key=lambda path: path.stat().st_mtime,
            reverse=True
        )

        if backup_history:

            st.caption(
                f"Total saved backups: {len(backup_history)}"
            )

            for backup_path in backup_history:

                col1, col2, col3 = st.columns([3, 1, 2])

                with col1:
                    st.write(f"📦 **{backup_path.name}**")

                    saved_time = datetime.fromtimestamp(
                        backup_path.stat().st_mtime
                    ).strftime("%d-%m-%Y %I:%M %p")

                    st.caption(f"Saved: {saved_time}")

                with col2:
                    file_size = backup_path.stat().st_size / 1024
                    st.caption(f"{file_size:.1f} KB")

                with col3:
                    st.download_button(
                        label="📥 Download",
                        data=backup_path.read_bytes(),
                        file_name=backup_path.name,
                        mime="application/zip",
                        key=f"download_backup_{backup_path.name}",
                        use_container_width=True
                    )

            st.divider()

            st.subheader("🗑️ Manage Saved Backups")

            backup_names = [
                backup.name for backup in backup_history
            ]

            selected_backup_name = st.selectbox(
                "Select Backup to Delete",
                backup_names,
                key="backup_delete_selection"
            )

            if st.button(
                "🗑️ Delete Selected Backup",
                key="request_backup_delete",
                use_container_width=True
            ):
                st.session_state.backup_delete_target = selected_backup_name
                st.rerun()

            delete_target = st.session_state.get(
                "backup_delete_target"
            )

            if delete_target and delete_target in backup_names:

                st.warning(
                    f"Are you sure you want to delete "
                    f"{delete_target}?"
                )

                confirm_col, cancel_col = st.columns(2)

                with confirm_col:

                    if st.button(
                        "Yes, Delete",
                        key="confirm_backup_delete",
                        use_container_width=True
                    ):

                        target_path = BACKUP_DIR / delete_target

                        if (
                            target_path.exists()
                            and target_path.parent.resolve() == BACKUP_DIR.resolve()
                            and target_path.name.startswith("OrgSync_Backup_")
                            and target_path.suffix == ".zip"
                        ):

                            target_path.unlink()

                            log_activity(
                                st.session_state.username,
                                "Backup Deleted",
                                f"Deleted backup: {delete_target}"
                            )

                            st.session_state.backup_delete_target = ""

                            st.success("Backup deleted successfully!")
                            st.rerun()

                        else:
                            st.error("Backup file could not be found.")

                with cancel_col:

                    if st.button(
                        "Cancel",
                        key="cancel_backup_delete",
                        use_container_width=True
                    ):
                        st.session_state.backup_delete_target = ""
                        st.rerun()
        else:
            st.info("No saved backups found yet.")

    else:
        st.info("The backup folder has not been created yet.")


# ==========================================
# ANALYTICS DASHBOARD
# ==========================================

elif menu == "📈 Analytics Dashboard":

    import pandas as pd
    import plotly.express as px

    st.markdown(
        '<div class="main-title">📈 Analytics Dashboard</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">'
        'Explore employee, salary, attendance and leave insights.'
        '</div>',
        unsafe_allow_html=True
    )

    # ======================================
    # KEY METRICS
    # ======================================

    total_employees = len(employee_directory)

    total_departments = len(set(
        emp.get("Department", "Not specified")
        for emp in employee_directory.values()
    ))

    total_salary = sum(
        get_latest_salary(emp_id)
        for emp_id in employee_directory
    )

    pending_leaves = sum(
        1 for leave in leave_records
        if leave.get("Status", "Pending") == "Pending"
    )

    st.subheader("📊 Organization Overview")

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "👥 Total Employees",
        total_employees,
        help="Total registered employees"
    )

    col2.metric(
        "🏢 Departments",
        total_departments
    )

    col3.metric(
        "💰 Monthly Salary",
        f"₹{total_salary:,.2f}"
    )

    col4.metric(
        "📝 Pending Leaves",
        pending_leaves
    )
    st.divider()


    # ======================================
    # EMPLOYEE DISTRIBUTION
    # ======================================

    st.subheader("👥 Employee Distribution")

    col1, col2 = st.columns(2)

    department_counts = {}

    for emp in employee_directory.values():
        department = emp.get("Department", "Not specified")
        department_counts[department] = (
            department_counts.get(department, 0) + 1
        )

    gender_counts = {}

    for emp in employee_directory.values():
        gender = emp.get("Gender", "Not specified")
        gender_counts[gender] = (
            gender_counts.get(gender, 0) + 1
        )

    with col1:
        st.markdown("**Employees by Department**")

        if department_counts:
            department_df = pd.DataFrame(
                list(department_counts.items()),
                columns=["Department", "Employees"]
            )

            fig = px.pie(
                department_df,
                names="Department",
                values="Employees",
                title="Department-wise Employee Distribution",
                hole=0.45
            )

            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No department data available.")

    with col2:
        st.markdown("**Employees by Gender**")

        if gender_counts:
            gender_df = pd.DataFrame(
                list(gender_counts.items()),
                columns=["Gender", "Employees"]
            )

            fig = px.pie(
                gender_df,
                names="Gender",
                values="Employees",
                title="Employee Gender Distribution",
                hole=0.4
            )

            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No gender data available.")


    st.divider()


    # ======================================
    # SALARY ANALYTICS
    # ======================================

    st.subheader("💰 Salary Analysis by Department")

    salary_department = {}

    for emp_id, emp in employee_directory.items():

        department = emp.get("Department", "Not specified")

        salary_department[department] = (
            salary_department.get(department, 0)
            + get_latest_salary(emp_id)
        )

    if salary_department:

        salary_df = pd.DataFrame(
            list(salary_department.items()),
            columns=["Department", "Total Salary"]
        )

        fig = px.bar(
            salary_df,
            x="Department",
            y="Total Salary",
            color="Department",
            title="Department-wise Monthly Salary",
            text_auto=".2s"
        )

        fig.update_layout(
            yaxis_title="Salary (₹)",
            xaxis_title="Department"
        )

        st.plotly_chart(fig, use_container_width=True)

    else:
        st.info("No salary information available.")

    st.divider()

    # ======================================
    # ATTENDANCE ANALYTICS
    # ======================================

    st.subheader("📅 Monthly Attendance Trends")

    monthly_attendance = {}

    for recorded_date, records in attendance_records.items():

        try:
            record_date = datetime.strptime(
                recorded_date, "%Y-%m-%d"
            )

        except ValueError:
            continue

        month = record_date.strftime("%Y-%m")

        if month not in monthly_attendance:

            monthly_attendance[month] = {
                "Present": 0,
                "Absent": 0,
                "On Leave": 0
            }

        for status in records.values():

            if status in monthly_attendance[month]:
                monthly_attendance[month][status] += 1

    if monthly_attendance:

        attendance_df = pd.DataFrame.from_dict(
            monthly_attendance,
            orient="index"
        ).sort_index()

        st.line_chart(attendance_df)

    else:
        st.info("No attendance records available yet.")

    st.divider()

    # ======================================
    # LEAVE ANALYTICS
    # ======================================

    st.subheader("📝 Leave Application Statistics")

    leave_status_counts = {
        "Pending": 0,
        "Approved": 0,
        "Rejected": 0
    }

    for leave in leave_records:

        status = leave.get("Status", "Pending")

        if status in leave_status_counts:
            leave_status_counts[status] += 1

    if leave_records:

        leave_df = pd.DataFrame(
            {"Applications": leave_status_counts}
        )

        st.bar_chart(leave_df)

    else:
        st.info("No leave applications available yet.")

    st.divider()

    # ======================================
    # EMPLOYEE JOINING TRENDS
    # ======================================

    st.subheader("📈 Employee Joining Trends")

    joining_counts = {}

    for emp in employee_directory.values():

        dates = emp.get("Dates", ())

        if len(dates) > 1:

            try:
                joining_date = datetime.strptime(
                    str(dates[1]), "%d-%m-%Y"
                )

                month = joining_date.strftime("%Y-%m")

                joining_counts[month] = (
                    joining_counts.get(month, 0) + 1
                )

            except ValueError:
                continue

    if joining_counts:

        joining_df = pd.DataFrame(
            {"New Employees": joining_counts}
        ).sort_index()

        joining_df = joining_df.reset_index()
        joining_df.columns = ["Month", "New Employees"]

        fig = px.line(
            joining_df,
            x="Month",
            y="New Employees",
            markers=True,
            title="Monthly Employee Joining Trends"
        )

        fig.update_layout(
            xaxis_title="Month",
            yaxis_title="Number of Employees"
        )

        st.plotly_chart(fig, use_container_width=True)

    else:
        st.info("No employee joining date information available.")


# ==========================================
# BIRTHDAY & ANNIVERSARY NOTIFICATIONS
# ==========================================

elif menu == "🎉 Birthday & Anniversary":

    st.markdown(
        '<div class="main-title">🎉 Birthday & Anniversary</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">'
        'Celebrate employee birthdays and work anniversaries.'
        '</div>',
        unsafe_allow_html=True
    )

    today = date.today()

    def next_annual_date(month, day, start_date):

        year = start_date.year

        try:
            event_date = date(year, month, day)

        except ValueError:
            # Handle February 29 in non-leap years
            event_date = date(year, 2, 28)

        if event_date < start_date:

            year += 1

            try:
                event_date = date(year, month, day)

            except ValueError:
                event_date = date(year, 2, 28)

        return event_date

    upcoming_events = []

    for emp_id, details in employee_directory.items():

        dates = details.get("Dates", ())

        if len(dates) < 2:
            continue

        try:
            dob = datetime.strptime(
                str(dates[0]), "%d-%m-%Y"
            ).date()

            joining_date = datetime.strptime(
                str(dates[1]), "%d-%m-%Y"
            ).date()

        except (ValueError, TypeError):
            continue

        employee_name = details.get("Name", "Unknown")

        # BIRTHDAY

        birthday = next_annual_date(
            dob.month,
            dob.day,
            today
        )

        birthday_days = (birthday - today).days

        if 0 <= birthday_days <= 30:

            upcoming_events.append({
                "Employee ID": emp_id,
                "Employee Name": employee_name,
                "Celebration": "🎂 Birthday",
                "Date": birthday.strftime("%d-%m-%Y"),
                "Days Remaining": birthday_days
            })

        # WORK ANNIVERSARY

        if joining_date <= today:

            anniversary = next_annual_date(
                joining_date.month,
                joining_date.day,
                today
            )

            years_completed = (
                anniversary.year - joining_date.year
            )

            if years_completed < 1:

                anniversary = next_annual_date(
                    joining_date.month,
                    joining_date.day,
                    date(today.year + 1, 1, 1)
                )

                years_completed = (
                    anniversary.year - joining_date.year
                )

            anniversary_days = (anniversary - today).days

            if 0 <= anniversary_days <= 30:

                upcoming_events.append({
                    "Employee ID": emp_id,
                    "Employee Name": employee_name,
                    "Celebration": (
                        f"🏆 {years_completed} Year Work Anniversary"
                    ),
                    "Date": anniversary.strftime("%d-%m-%Y"),
                    "Days Remaining": anniversary_days
                })

    upcoming_events.sort(
        key=lambda event: event["Days Remaining"]
    )

    # SUMMARY

    today_events = [
        event for event in upcoming_events
        if event["Days Remaining"] == 0
    ]

    birthday_count = sum(
        1 for event in upcoming_events
        if "Birthday" in event["Celebration"]
    )

    anniversary_count = len(upcoming_events) - birthday_count

    st.subheader("📊 Celebration Summary")

    col1, col2, col3 = st.columns(3)

    col1.metric("Today's Celebrations", len(today_events))
    col2.metric("Upcoming Birthdays", birthday_count)
    col3.metric("Upcoming Anniversaries", anniversary_count)

    st.divider()

    # TODAY'S CELEBRATIONS

    st.subheader("🎊 Celebrations Today")

    if today_events:

        for event in today_events:

            st.success(
                f"🎉 **{event['Employee Name']}** — "
                f"{event['Celebration']}"
            )

    else:

        st.info("No birthdays or work anniversaries today.")

    st.divider()

    # UPCOMING CELEBRATIONS

    st.subheader("📅 Upcoming Celebrations")

    if upcoming_events:

        st.caption("Showing celebrations within the next 30 days.")

        st.dataframe(
            upcoming_events,
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info(
            "No birthdays or work anniversaries "
            "in the next 30 days."
        )



# ==========================================
# CHANGE ADMIN PASSWORD
# ==========================================

elif menu == "🔐 Change Admin Password":

    st.markdown(
        '<div class="main-title">🔐 Change Admin Password</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">'
        'Update your administrator account password securely.'
        '</div>',
        unsafe_allow_html=True
    )

    st.subheader("🔑 Password Settings")

    with st.form(
        "change_admin_password_form",
        clear_on_submit=True
    ):

        current_password = st.text_input(
            "Current Password",
            type="password"
        )

        new_password = st.text_input(
            "New Password",
            type="password"
        )

        confirm_new_password = st.text_input(
            "Confirm New Password",
            type="password"
        )

        change_password = st.form_submit_button(
            "🔐 Update Password",
            use_container_width=True
        )

        if change_password:

            users = load_users()
            username = st.session_state.username

            if username not in users:
                st.error("Administrator account not found.")

            elif not verify_password(
                current_password,
                users[username]["password"]
                if isinstance(users[username], dict)
                else users[username]
            ):
                st.error("Current password is incorrect.")

            elif len(new_password) < 8:
                st.error(
                    "New password must contain at least 8 characters."
                )

            elif new_password != confirm_new_password:
                st.error("New passwords do not match.")

            elif verify_password(new_password, users[username]):
                st.error(
                    "New password must be different from the current password."
                )

            else:

                users[username] = hash_password(new_password)

                save_users(users)

                log_activity(
                    username,
                    "Password Changed",
                    "Administrator password updated successfully"
                )

                st.success(
                    "Administrator password updated successfully!"
                )




# ==========================================
# ADMIN ACCOUNT MANAGEMENT
# ==========================================

elif menu == "👥 Admin Account Management":

    if st.session_state.get("user_role") != "Admin":

        st.error("Access denied. Only Admin users can manage administrator accounts.")

    else:

        st.markdown(
            '<div class="main-title">👥 Admin Account Management</div>',
            unsafe_allow_html=True
        )

        st.markdown(
            '<div class="subtitle">'
            'Create and manage OrgSync administrator accounts.'
            '</div>',
            unsafe_allow_html=True
        )

        all_users = load_users()

        # Show only Admin accounts
        admin_users = {
            username: details
            for username, details in all_users.items()
            if (
                details.get("role", "Admin")
                if isinstance(details, dict)
                else "Admin"
            ) == "Admin"
        }

        # ADMIN ACCOUNT SUMMARY

        st.subheader("📊 Administrator Accounts")

        col1, col2 = st.columns(2)

        col1.metric("Total Admin Accounts", len(admin_users))
        col2.metric("Logged-in Admin", st.session_state.username)

        st.divider()

        # REGISTER NEW ADMIN

        st.subheader("➕ Create New Administrator")

        with st.form("create_new_admin_form"):

            new_admin_username = st.text_input("New Admin Username")

            new_admin_password = st.text_input(
                "Password",
                type="password"
            )

            confirm_admin_password = st.text_input(
                "Confirm Password",
                type="password"
            )

            create_admin = st.form_submit_button(
                "➕ Create Administrator",
                use_container_width=True
            )

            if create_admin:

                username_to_add = new_admin_username.strip()

                if not username_to_add:

                    st.error("Please enter a username.")

                elif any(
                    name.lower() == username_to_add.lower()
                    for name in all_users
                ):

                    st.error("This username already exists.")

                elif len(new_admin_password) < 8:

                    st.error("Password must contain at least 8 characters.")

                elif new_admin_password != confirm_admin_password:

                    st.error("Passwords do not match.")

                else:

                    all_users[username_to_add] = {
                        "password": hash_password(new_admin_password),
                        "role": "Admin",
                        "active": True
                    }

                    save_users(all_users)

                    log_activity(
                        st.session_state.username,
                        "Admin Account Created",
                        f"Created administrator account: {username_to_add}"
                    )

                    st.success("Administrator account created successfully!")
                    st.rerun()

        st.divider()

        # VIEW ADMIN ACCOUNTS

        st.subheader("📋 Registered Administrators")

        if admin_users:

            admin_table = [
                {
                    "Username": username,
                    "Role": "Admin",
                    "Account Status": (
                        "Currently Logged In"
                        if username == st.session_state.username
                        else "Registered"
                    )
                }
                for username in admin_users
            ]

            st.dataframe(
                admin_table,
                use_container_width=True,
                hide_index=True
            )

        else:

            st.info("No administrator accounts found.")

        st.divider()

        # DELETE ADMIN ACCOUNT

        st.subheader("🗑️ Delete Administrator Account")

        other_admins = [
            username
            for username in admin_users
            if username != st.session_state.username
        ]

        if other_admins:

            selected_admin = st.selectbox(
                "Select Administrator to Delete",
                other_admins,
                key="delete_admin_selection"
            )

            if st.button(
                "🗑️ Delete Selected Administrator",
                use_container_width=True
            ):

                st.session_state.admin_delete_target = selected_admin
                st.rerun()

            delete_target = st.session_state.get(
                "admin_delete_target"
            )

            if delete_target:

                st.warning(
                    f"Are you sure you want to delete "
                    f"administrator account: {delete_target}?"
                )

                col1, col2 = st.columns(2)

                with col1:

                    if st.button(
                        "Yes, Delete Account",
                        key="confirm_admin_deletion"
                    ):

                        latest_users = load_users()

                        latest_admins = [
                            username
                            for username, details in latest_users.items()
                            if (
                                details.get("role", "Admin")
                                if isinstance(details, dict)
                                else "Admin"
                            ) == "Admin"
                        ]

                        if (
                            delete_target in latest_admins
                            and delete_target != st.session_state.username
                            and len(latest_admins) > 1
                        ):

                            del latest_users[delete_target]
                            save_users(latest_users)

                            log_activity(
                                st.session_state.username,
                                "Admin Account Deleted",
                                f"Deleted administrator: {delete_target}"
                            )

                            st.success(
                                "Administrator account deleted successfully!"
                            )

                        else:

                            st.error(
                                "Account cannot be deleted. "
                                "At least one administrator must remain."
                            )

                        st.session_state.admin_delete_target = ""
                        st.rerun()

                with col2:

                    if st.button(
                        "Cancel",
                        key="cancel_admin_deletion"
                    ):

                        st.session_state.admin_delete_target = ""
                        st.rerun()

        else:

            st.info(
                "No other administrator accounts are available to delete."
            )



# ==========================================
# USER MANAGEMENT
# ==========================================

elif menu == "👥 User Management":

    if st.session_state.get("user_role") != "Admin":

        st.error("Access denied. Only Admin users can manage accounts.")

    else:

        st.markdown(
            '<div class="main-title">👥 User Management</div>',
            unsafe_allow_html=True
        )

        st.markdown(
            '<div class="subtitle">'
            'Create and manage OrgSync user accounts and roles.'
            '</div>',
            unsafe_allow_html=True
        )

        users = load_users()

        st.subheader("➕ Create New User")

        # Select user role
        new_role = st.selectbox(
            "Assign Role",
            USER_ROLES,
            key="new_user_role"
        )

        # Employee ID mapping
        employee_id = None

        if new_role == "Employee":

            employee_ids = list(employee_directory.keys())

            linked_employee_ids = [
                details.get("employee_id")
                for details in users.values()
                if isinstance(details, dict)
                and details.get("employee_id")
            ]

            available_employee_ids = [
                emp_id
                for emp_id in employee_ids
                if emp_id not in linked_employee_ids
            ]

            if available_employee_ids:

                employee_id = st.selectbox(
                    "Link Employee ID",
                    available_employee_ids,
                    key="linked_employee_id"
                )

            else:

                st.warning(
                    "No unlinked employee records are available. "
                    "Add an employee or check existing account mappings."
                )

        with st.form("create_user_form"):

            new_username = st.text_input("Username")

            new_password = st.text_input(
                "Password",
                type="password"
            )

            confirm_password = st.text_input(
                "Confirm Password",
                type="password"
            )

            create_user = st.form_submit_button(
                "➕ Create User Account",
                use_container_width=True,
                disabled=(
                    new_role == "Employee"
                    and employee_id is None
                )
            )

            if create_user:

                username_to_add = new_username.strip()

                if not username_to_add:

                    st.error("Please enter a username.")

                elif any(
                    name.lower() == username_to_add.lower()
                    for name in users
                ):

                    st.error("This username already exists.")

                elif len(new_password) < 8:

                    st.error(
                        "Password must contain at least 8 characters."
                    )

                elif new_password != confirm_password:

                    st.error("Passwords do not match.")

                elif (
                    new_role == "Employee"
                    and not employee_id
                ):

                    st.error("Please select an Employee ID.")

                else:

                    users[username_to_add] = {
                        "password": hash_password(new_password),
                        "role": new_role,
                        "employee_id": employee_id,
                        "active": True
                    }

                    save_users(users)

                    log_activity(
                        st.session_state.username,
                        "User Account Created",
                        f"Created {new_role} account: "
                        f"{username_to_add}"
                    )

                    st.success(
                        f"{new_role} account created successfully!"
                    )

                    st.rerun()

        st.divider()

        st.subheader("📋 Registered User Accounts")

        if users:

            user_table = [
                {
                    "Username": username,
                    "Role": (
                        details.get("role", "Admin")
                        if isinstance(details, dict)
                        else "Admin"
                    ),
                    "Employee ID": (
                        details.get("employee_id") or "Not Linked"
                        if isinstance(details, dict)
                        else "Not Linked"
                    ),
                    "Account Status": (
                        "Active"
                        if (
                            not isinstance(details, dict)
                            or details.get("active", True)
                        )
                        else "Deactivated"
                    )
                }
                for username, details in users.items()
            ]

            st.dataframe(
                user_table,
                use_container_width=True,
                hide_index=True
            )

            st.divider()


            # ACCOUNT ACTIVATION / DEACTIVATION

            st.subheader("🔐 Manage Account Status")

            selected_account = st.selectbox(
                "Select Account",
                list(users.keys()),
                key="account_status_selection"
            )

            selected_details = users[selected_account]

            is_active = (
                selected_details.get("active", True)
                if isinstance(selected_details, dict)
                else True
            )

            st.write(
                f"Current Status: {'🟢 Active' if is_active else '🔴 Deactivated'}"
            )

            if selected_account == st.session_state.get("username"):
                st.warning("You cannot deactivate your own account.")

            elif is_active:

                if st.button(
                    "🔴 Deactivate Account",
                    use_container_width=True,
                    key="deactivate_selected_account"
                ):

                    latest_users = load_users()

                    target_details = latest_users[selected_account]

                    if isinstance(target_details, str):
                        target_details = {
                            "password": target_details,
                            "role": "Admin",
                            "active": True
                        }
                        latest_users[selected_account] = target_details

                    active_admins = [
                        username
                        for username, details in latest_users.items()
                        if isinstance(details, dict)
                        and details.get("role", "Admin") == "Admin"
                        and details.get("active", True)
                    ]

                    if (
                        target_details.get("role", "Admin") == "Admin"
                        and len(active_admins) <= 1
                    ):
                        st.error("The last active Admin account cannot be deactivated.")

                    else:
                        target_details["active"] = False
                        save_users(latest_users)

                        log_activity(
                            st.session_state.get("username", "Admin"),
                            "Account Deactivated",
                            f"Deactivated account: {selected_account}"
                        )

                        st.success("Account deactivated successfully!")
                        st.rerun()

            else:

                if st.button(
                    "🟢 Activate Account",
                    use_container_width=True,
                    key="activate_selected_account"
                ):

                    latest_users = load_users()

                    if isinstance(latest_users[selected_account], str):
                        latest_users[selected_account] = {
                            "password": latest_users[selected_account],
                            "role": "Admin",
                            "active": True
                        }
                    else:
                        latest_users[selected_account]["active"] = True

                    save_users(latest_users)

                    log_activity(
                        st.session_state.get("username", "Admin"),
                        "Account Activated",
                        f"Activated account: {selected_account}"
                    )

                    st.success("Account activated successfully!")
                    st.rerun()

            st.divider()

            # LINK ALL USER ACCOUNTS TO EMPLOYEES

            st.subheader("🔗 Link User Accounts to Employees")

            unlinked_users = [
                username
                for username, details in users.items()
                if isinstance(details, dict)
                and (
                    not details.get("employee_id")
                    or details.get("employee_id") not in employee_directory
                )
            ]

            linked_employee_ids = [
                details.get("employee_id")
                for details in users.values()
                if isinstance(details, dict)
                and details.get("employee_id")
                and details.get("employee_id") in employee_directory
            ]

            available_employee_ids = [
                emp_id
                for emp_id in employee_directory
                if emp_id not in linked_employee_ids
            ]

            if unlinked_users and available_employee_ids:

                selected_user = st.selectbox(
                    "Select User Account",
                    unlinked_users,
                    key="all_user_link_selection"
                )

                selected_employee_id = st.selectbox(
                    "Select Employee Record",
                    available_employee_ids,
                    key="all_employee_link_selection"
                )

                if st.button(
                    "🔗 Link Account",
                    use_container_width=True,
                    key="link_any_user_account"
                ):

                    latest_users = load_users()

                    if (
                        selected_user in latest_users
                        and selected_employee_id in employee_directory
                        and not any(
                            isinstance(details, dict)
                            and details.get("employee_id") == selected_employee_id
                            for username, details in latest_users.items()
                            if username != selected_user
                        )
                    ):

                        latest_users[selected_user]["employee_id"] = (
                            selected_employee_id
                        )

                        save_users(latest_users)

                        log_activity(
                            st.session_state.username,
                            "User Account Linked",
                            f"Linked {selected_user} with "
                            f"{selected_employee_id}"
                        )

                        st.success(
                            "User account linked successfully!"
                        )

                        st.rerun()

                    else:

                        st.error(
                            "Account or employee record is no longer available. "
                            "Please refresh and try again."
                        )

            elif not unlinked_users:

                st.success(
                    "All user accounts are linked to employee records."
                )

            else:

                st.warning(
                    "No unlinked employee records are available."
                )


            st.divider()

            st.subheader("🗑️ Delete Unlinked User Accounts")

            # Find accounts without a linked Employee ID
            
            unlinked_users = [
                username
                for username, details in users.items()
                if (
                    not isinstance(details, dict)
                    or not details.get("employee_id")
                    or details.get("employee_id") not in employee_directory
                )
            ]


            if unlinked_users:

                selected_user = st.selectbox(
                    "Select Account to Delete",
                    unlinked_users,
                    key="unlinked_user_delete_selection"
                )

                if st.button(
                    "🗑️ Delete Selected User Account",
                    use_container_width=True
                ):
                    st.session_state.unlinked_user_delete_target = selected_user
                    st.rerun()

                delete_target = st.session_state.get(
                    "unlinked_user_delete_target"
                )

                if delete_target:

                    st.warning(
                        f"Are you sure you want to delete "
                        f"the account '{delete_target}'?"
                    )

                    col1, col2 = st.columns(2)

                    with col1:

                        if st.button(
                            "Yes, Delete Account",
                            key="confirm_unlinked_user_deletion"
                        ):

                            latest_users = load_users()

                            if delete_target in latest_users:

                                target_details = latest_users[delete_target]

                                target_role = (
                                    target_details.get("role", "Admin")
                                    if isinstance(target_details, dict)
                                    else "Admin"
                                )

                                admin_count = sum(
                                    1
                                    for uname, details in latest_users.items()
                                    if (
                                        details.get("role", "Admin")
                                        if isinstance(details, dict)
                                        else "Admin"
                                    ) == "Admin"
                                )

                                # Prevent deletion if this is the last admin account
                                if (
                                    target_role == "Admin"
                                    and admin_count == 1
                                ):
                                    st.error(
                                        "At least one administrator account must remain in the system."
                                    )
                                else:

                                    del latest_users[delete_target]

                                    save_users(latest_users)

                                    log_activity(
                                        st.session_state.username,
                                        "User Account Deleted",
                                        f"Deleted unlinked account: {delete_target}"
                                    )

                                    st.session_state.unlinked_user_delete_target = ""

                                    st.success(
                                        "User account deleted successfully!"
                                    )

                                    st.rerun()
                                    st.success(
                                        "User account deleted successfully!"
                                    )

                                    st.rerun()

                            else:
                                st.error("User account no longer exists.")

                    with col2:

                        if st.button(
                            "Cancel",
                            key="cancel_unlinked_user_deletion"
                        ):
                            st.session_state.unlinked_user_delete_target = ""
                            st.rerun()

            else:
                st.info("No unlinked user accounts available for deletion.")

        else:

            st.info("No user accounts are registered yet.")


# ==========================================
# FOOTER
# ==========================================

st.markdown(
    """
    <div class="footer">
        © 2026 <b>OrgSync</b> | Employee Management System
        <br>
        Simplifying Employee Management
    </div>
    """,
    unsafe_allow_html=True
)

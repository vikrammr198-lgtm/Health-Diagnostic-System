from datetime import datetime
from functools import wraps
import hmac
import logging
import os
import traceback

from flask import (
    Flask,
    flash,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
import mysql.connector
import pdfkit
from pymongo.errors import PyMongoError
from werkzeug.middleware.proxy_fix import ProxyFix

from database import get_mongo_db


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

DEFAULT_SECRET_KEY = "your_secret_key_here"

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

app.secret_key = os.getenv("SECRET_KEY", DEFAULT_SECRET_KEY)
if app.secret_key == DEFAULT_SECRET_KEY:
    logger.warning(
        "Using default SECRET_KEY; set a random SECRET_KEY in .env for production."
    )

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
)

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")


# ---------- Auth helper ----------

def admin_required(view_func):
    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if not session.get("admin_logged_in"):
            flash("Please login as admin to access this page.", "error")
            return redirect(url_for("login"))

        return view_func(*args, **kwargs)

    return wrapped_view


# ---------- PDFKit configuration ----------

if os.name == "nt":
    PDFKIT_CONFIG = pdfkit.configuration(
        wkhtmltopdf=r"C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe"
    )
else:
    PDFKIT_CONFIG = pdfkit.configuration(wkhtmltopdf="/usr/bin/wkhtmltopdf")


# ---------- MySQL connection helper ----------

def get_mysql_connection():
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "health_system"),
        connection_timeout=5,
    )


# ---------- Health check ----------

@app.route("/health")
def health():
    status = {"status": "ok", "mysql": "ok", "mongodb": "ok"}
    http_code = 200

    conn = None
    cursor = None
    try:
        conn = get_mysql_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT 1")
        cursor.fetchone()
    except Exception as e:
        logger.error("Healthcheck MySQL error: %s", e)
        status["mysql"] = "error"
        status["status"] = "degraded"
        http_code = 503
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()

    try:
        mongo_db = get_mongo_db()
        mongo_db.command("ping")
    except Exception as e:
        logger.error("Healthcheck MongoDB error: %s", e)
        status["mongodb"] = "error"
        status["status"] = "degraded"
        http_code = 503

    return jsonify(status), http_code


# ---------- Login ----------

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")

        valid_user = hmac.compare_digest(username, ADMIN_USERNAME)
        valid_pass = hmac.compare_digest(password, ADMIN_PASSWORD)

        if valid_user and valid_pass:
            session["admin_logged_in"] = True
            flash("Logged in as admin.", "success")
            return redirect(url_for("index"))

        flash("Invalid username or password.", "error")
        return render_template("login.html")

    return render_template("login.html")


# ---------- Home ----------

@app.route("/")
@admin_required
def index():
    return render_template("index.html")


# ---------- Logout ----------

@app.route("/logout")
def logout():
    session.pop("admin_logged_in", None)
    flash("Logged out.", "success")
    return redirect(url_for("login"))


# ---------- Patients ----------

@app.route("/patients")
@admin_required
def patients():
    conn = get_mysql_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("SELECT * FROM patient ORDER BY Patient_ID ASC")
        patients = cursor.fetchall()
        return render_template("patients.html", patients=patients)
    finally:
        cursor.close()
        conn.close()


# ---------- Add Patient ----------

@app.route("/add_patient", methods=["GET", "POST"])
@admin_required
def add_patient():
    if request.method == "POST":
        name = request.form.get("name")
        age = request.form.get("age") or None
        gender = request.form.get("gender")
        phone = request.form.get("phone")
        address = request.form.get("address")

        conn = get_mysql_connection()
        cursor = conn.cursor()

        try:
            insert_query = """
                INSERT INTO patient
                (Name, Age, Gender, Phone, Address)
                VALUES (%s, %s, %s, %s, %s)
            """
            cursor.execute(insert_query, (name, age, gender, phone, address))
            conn.commit()
            flash("Patient added successfully.", "success")
            return redirect(url_for("patients"))
        except Exception as e:
            conn.rollback()
            logger.error("Add patient error: %s", e)
            flash("Failed to add patient.", "error")
            return redirect(url_for("add_patient"))
        finally:
            cursor.close()
            conn.close()

    return render_template("add_patient.html")


# ---------- Diagnosis ----------

@app.route("/diagnosis", methods=["GET", "POST"])
@admin_required
def diagnosis():
    conn = get_mysql_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            "SELECT Patient_ID, Name FROM patient ORDER BY Name"
        )
        patients = cursor.fetchall()

        if request.method == "POST":
            patient_id = request.form.get("patient_id")
            symptoms = request.form.get("symptoms")
            disease = request.form.get("disease")
            prescription = request.form.get("prescription")
            diagnosis_text = request.form.get("diagnosis_text")
            now = datetime.now()

            insert_query = """
                INSERT INTO diagnosis
                (
                    Patient_ID,
                    Symptoms,
                    Disease,
                    Prescription,
                    Diagnosis_Text,
                    Diagnosis_Date
                )
                VALUES (%s, %s, %s, %s, %s, %s)
            """
            cursor.execute(
                insert_query,
                (
                    patient_id,
                    symptoms,
                    disease,
                    prescription,
                    diagnosis_text,
                    now,
                ),
            )
            diagnosis_id = cursor.lastrowid

            # Save report in MongoDB before committing MySQL so failures roll back cleanly
            mongo_db = get_mongo_db()
            if mongo_db is not None:
                mongo_db.medical_reports.insert_one(
                    {
                        "patient_id": int(patient_id),
                        "diagnosis_id": int(diagnosis_id),
                        "symptoms": symptoms,
                        "disease": disease,
                        "prescription": prescription,
                        "diagnosis_text": diagnosis_text,
                        "diagnosis_date": now,
                    }
                )

            conn.commit()
            flash("Diagnosis added successfully.", "success")
            return redirect(url_for("diagnosis"))

        cursor.execute(
            """
            SELECT
                d.Diagnosis_ID,
                d.Patient_ID,
                p.Name,
                d.Symptoms,
                d.Disease,
                d.Prescription,
                d.Diagnosis_Text,
                d.Diagnosis_Date
            FROM diagnosis d
            JOIN patient p
                ON d.Patient_ID = p.Patient_ID
            ORDER BY
                d.Diagnosis_ID DESC
            """
        )
        diagnoses = cursor.fetchall()
        return render_template(
            "diagnosis.html",
            patients=patients,
            diagnoses=diagnoses,
        )

    except Exception:
        conn.rollback()
        traceback.print_exc()
        flash("Failed to add diagnosis. Please try again.", "error")
        return redirect(url_for("diagnosis"))

    finally:
        cursor.close()
        conn.close()


# ---------- Reports (MongoDB) ----------

@app.route("/reports")
@admin_required
def reports():
    mongo_db = get_mongo_db()
    medical_reports = []

    if mongo_db is not None:
        try:
            medical_reports = list(
                mongo_db.medical_reports.find().sort("diagnosis_date", -1)
            )
        except PyMongoError as e:
            logger.error("MongoDB reports error: %s", e)
            flash("Failed to load reports from MongoDB.", "error")

    return render_template(
        "reports.html",
        medical_reports=medical_reports,
    )


# ---------- Bills List ----------

@app.route("/bills")
@admin_required
def bills():
    conn = get_mysql_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        query = """
            SELECT
                b.BillID,
                b.Diagnosis_ID,
                b.Patient_ID,
                b.Treatment,
                b.Amount,
                b.PaymentStatus,
                b.PaymentMode,
                b.PaymentDate,
                b.CreatedAt,
                p.Name,
                p.Age,
                p.Gender
            FROM bill b
            JOIN patient p
                ON b.Patient_ID = p.Patient_ID
            ORDER BY
                b.BillID ASC
        """
        cursor.execute(query)
        bills = cursor.fetchall()
        return render_template("bill.html", bills=bills)
    finally:
        cursor.close()
        conn.close()


# ---------- Mark Bill as Paid ----------

@app.route("/bills/<int:bill_id>/mark_paid", methods=["POST"])
@admin_required
def mark_paid(bill_id):
    payment_mode = request.form.get("payment_mode", "Cash")

    conn = get_mysql_connection()
    cursor = conn.cursor()

    try:
        update_query = """
            UPDATE bill
            SET
                PaymentStatus = %s,
                PaymentMode = %s,
                PaymentDate = %s
            WHERE BillID = %s
        """
        cursor.execute(
            update_query,
            ("Paid", payment_mode, datetime.now(), bill_id),
        )
        conn.commit()
        flash(f"Bill {bill_id} marked as Paid.", "success")
        return redirect(url_for("bills"))
    except Exception as e:
        conn.rollback()
        logger.error("Mark bill paid error: %s", e)
        flash("Failed to update bill.", "error")
        return redirect(url_for("bills"))
    finally:
        cursor.close()
        conn.close()


# ---------- Bill PDF ----------

@app.route("/bills/<int:bill_id>/pdf")
@admin_required
def bill_pdf(bill_id):
    conn = get_mysql_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        query = """
            SELECT
                b.BillID,
                b.Diagnosis_ID,
                b.Patient_ID,
                b.Treatment,
                b.Amount,
                b.PaymentStatus,
                b.PaymentMode,
                b.PaymentDate,
                b.CreatedAt,
                p.Name,
                p.Age,
                p.Gender
            FROM bill b
            JOIN patient p
                ON b.Patient_ID = p.Patient_ID
            WHERE b.BillID = %s
        """
        cursor.execute(query, (bill_id,))
        bill = cursor.fetchone()
    finally:
        cursor.close()
        conn.close()

    if not bill:
        flash(f"Bill {bill_id} not found.", "error")
        return redirect(url_for("bills"))

    html = render_template("bill_pdf.html", bill=bill)

    pdf = pdfkit.from_string(
        html,
        False,
        configuration=PDFKIT_CONFIG,
        options={"encoding": "UTF-8", "quiet": ""},
    )

    response = make_response(pdf)
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = (
        f"attachment; filename=Bill_{bill_id}.pdf"
    )
    return response


# ---------- Main ----------

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)

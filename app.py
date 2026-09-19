from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, Response, make_response, session
)
import mysql.connector
from datetime import datetime
import pdfkit
from database import get_mongo_db
from bson.objectid import ObjectId
from functools import wraps
import os


app = Flask(__name__)

# Secret key
app.secret_key = os.getenv(
    "SECRET_KEY",
    "your_secret_key_here"
)


# ---------- Auth helper ----------

def admin_required(view_func):
    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if not session.get('admin_logged_in'):
            flash(
                'Please login as admin to access this page.',
                'error'
            )
            return redirect(url_for('login'))

        return view_func(*args, **kwargs)

    return wrapped_view


# ---------- PDFKit configuration ----------

if os.name == "nt":
    PDFKIT_CONFIG = pdfkit.configuration(
        wkhtmltopdf=r"C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe"
    )
else:
    PDFKIT_CONFIG = pdfkit.configuration(
        wkhtmltopdf="/usr/bin/wkhtmltopdf"
    )


# ---------- MySQL connection helper ----------

def get_mysql_connection():
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "health_system")
    )


# ---------- Login ----------

@app.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':

        username = request.form.get('username')
        password = request.form.get('password')

        # Admin credentials
        if username == 'admin' and password == 'admin123':

            session['admin_logged_in'] = True

            flash(
                'Logged in as admin.',
                'success'
            )

            return redirect(url_for('index'))

        else:

            flash(
                'Invalid username or password.',
                'error'
            )

            return render_template('login.html')

    return render_template('login.html')


# ---------- Home ----------

@app.route('/')
@admin_required
def index():

    return render_template('index.html')


# ---------- Logout ----------

@app.route('/logout')
def logout():

    session.pop(
        'admin_logged_in',
        None
    )

    flash(
        'Logged out.',
        'success'
    )

    return redirect(url_for('login'))


# ---------- Patients ----------

@app.route('/patients')
@admin_required
def patients():

    conn = get_mysql_connection()
    cursor = conn.cursor(dictionary=True)

    try:

        cursor.execute(
            "SELECT * FROM patient ORDER BY Patient_ID ASC"
        )

        patients = cursor.fetchall()

        return render_template(
            'patients.html',
            patients=patients
        )

    finally:

        cursor.close()
        conn.close()


# ---------- Add Patient ----------

@app.route('/add_patient', methods=['GET', 'POST'])
@admin_required
def add_patient():

    if request.method == 'POST':

        name = request.form.get('name')
        age = request.form.get('age')
        gender = request.form.get('gender')
        phone = request.form.get('phone')
        address = request.form.get('address')

        conn = get_mysql_connection()
        cursor = conn.cursor()

        try:

            insert_query = """
                INSERT INTO patient
                (Name, Age, Gender, Phone, Address)
                VALUES (%s, %s, %s, %s, %s)
            """

            cursor.execute(
                insert_query,
                (
                    name,
                    age,
                    gender,
                    phone,
                    address
                )
            )

            conn.commit()

            flash(
                'Patient added successfully.',
                'success'
            )

            return redirect(
                url_for('patients')
            )

        except Exception as e:

            conn.rollback()

            print(
                f"Add patient error: {e}"
            )

            flash(
                'Failed to add patient.',
                'error'
            )

            return redirect(
                url_for('add_patient')
            )

        finally:

            cursor.close()
            conn.close()

    return render_template(
        'add_patient.html'
    )


# ---------- Diagnosis ----------

@app.route('/diagnosis', methods=['GET', 'POST'])
@admin_required
def diagnosis():

    conn = get_mysql_connection()
    cursor = conn.cursor(dictionary=True)

    try:

        # Patients for dropdown
        cursor.execute(
            "SELECT Patient_ID, Name "
            "FROM patient "
            "ORDER BY Name"
        )

        patients = cursor.fetchall()

        # ---------- Add Diagnosis ----------

        if request.method == 'POST':

            patient_id = request.form.get('patient_id')
            symptoms = request.form.get('symptoms')
            disease = request.form.get('disease')
            prescription = request.form.get('prescription')
            diagnosis_text = request.form.get('diagnosis_text')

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
                VALUES
                (
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    %s
                )
            """

            cursor.execute(
                insert_query,
                (
                    patient_id,
                    symptoms,
                    disease,
                    prescription,
                    diagnosis_text,
                    datetime.now()
                )
            )

            # Get generated Diagnosis_ID
            diagnosis_id = cursor.lastrowid

            # Commit MySQL transaction
            conn.commit()

            # ---------- Save report in MongoDB ----------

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
                        "diagnosis_date": datetime.now()
                    }
                )

            # --------------------------------------------

            flash(
                'Diagnosis added successfully.',
                'success'
            )

            return redirect(
                url_for('diagnosis')
            )

        # ---------- List Recent Diagnoses ----------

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
            'diagnosis.html',
            patients=patients,
            diagnoses=diagnoses
        )

    except Exception as e:

        # Rollback any unfinished MySQL transaction
        conn.rollback()

        # Print complete error in Docker logs
        import traceback
        traceback.print_exc()

        flash(
            'Failed to add diagnosis. Please try again.',
            'error'
        )

        return redirect(
            url_for('diagnosis')
        )

    finally:

        cursor.close()
        conn.close()

# ---------- Reports (MongoDB) ----------

@app.route('/reports')
@admin_required
def reports():

    mongo_db = get_mongo_db()

    medical_reports = []

    if mongo_db is not None:

        medical_reports = list(
            mongo_db.medical_reports.find()
            .sort(
                "diagnosis_date",
                -1
            )
        )

    return render_template(
        'reports.html',
        medical_reports=medical_reports
    )


# ---------- Bills List ----------

@app.route('/bills')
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

        return render_template(
            'bill.html',
            bills=bills
        )

    finally:

        cursor.close()
        conn.close()


# ---------- Mark Bill as Paid ----------

@app.route(
    '/bills/<int:bill_id>/mark_paid',
    methods=['POST']
)
@admin_required
def mark_paid(bill_id):

    payment_mode = request.form.get(
        'payment_mode',
        'Cash'
    )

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
            (
                'Paid',
                payment_mode,
                datetime.now(),
                bill_id
            )
        )

        conn.commit()

        flash(
            f'Bill {bill_id} marked as Paid.',
            'success'
        )

        return redirect(
            url_for('bills')
        )

    except Exception as e:

        conn.rollback()

        print(
            f"Mark bill paid error: {e}"
        )

        flash(
            'Failed to update bill.',
            'error'
        )

        return redirect(
            url_for('bills')
        )

    finally:

        cursor.close()
        conn.close()


# ---------- Bill PDF ----------

@app.route(
    '/bills/<int:bill_id>/pdf'
)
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

        cursor.execute(
            query,
            (bill_id,)
        )

        bill = cursor.fetchone()

    finally:

        cursor.close()
        conn.close()

    if not bill:

        flash(
            f'Bill {bill_id} not found.',
            'error'
        )

        return redirect(
            url_for('bills')
        )

    # Render HTML
    html = render_template(
        'bill_pdf.html',
        bill=bill
    )

    # Generate PDF
    pdf = pdfkit.from_string(
        html,
        False,
        configuration=PDFKIT_CONFIG
    )

    # Return PDF
    response = make_response(pdf)

    response.headers[
        'Content-Type'
    ] = 'application/pdf'

    response.headers[
        'Content-Disposition'
    ] = (
        f'attachment; '
        f'filename=Bill_{bill_id}.pdf'
    )

    return response


# ---------- Main ----------

if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=5000
    )
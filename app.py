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

app = Flask(__name__)
app.secret_key = 'your_secret_key_here'  # change to something random

# ---------- Auth helper ----------

def admin_required(view_func):
    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if not session.get('admin_logged_in'):
            flash('Please login as admin to access this page.', 'error')
            return redirect(url_for('login'))
        return view_func(*args, **kwargs)
    return wrapped_view

# ---------- pdfkit configuration (update path if needed) ----------

PDFKIT_CONFIG = pdfkit.configuration(
    wkhtmltopdf=r"C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe"
)

# ---------- MySQL connection helper ----------

def get_mysql_connection():
    return mysql.connector.connect(
        host='localhost',
        user='root',
        password='Vikram@220057',   # TODO: change
        database='health_system'
    )

# ---------- Login ----------

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        # Simple hard-coded admin credentials
        if username == 'admin' and password == 'admin123':
            session['admin_logged_in'] = True
            flash('Logged in as admin.', 'success')
            return redirect(url_for('index'))
        else:
            flash('Invalid username or password.', 'error')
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
    session.pop('admin_logged_in', None)
    flash('Logged out.', 'success')
    return redirect(url_for('login'))

# ---------- Patients ----------

@app.route('/patients')
@admin_required
def patients():
    conn = get_mysql_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM PATIENT ORDER BY Patient_ID ASC")
    patients = cursor.fetchall()

    cursor.close()
    conn.close()
    return render_template('patients.html', patients=patients)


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

        insert_query = """
            INSERT INTO PATIENT (Name, Age, Gender, Phone, Address)
            VALUES (%s, %s, %s, %s, %s)
        """
        cursor.execute(insert_query, (name, age, gender, phone, address))
        conn.commit()

        cursor.close()
        conn.close()

        flash('Patient added successfully.', 'success')
        return redirect(url_for('patients'))

    return render_template('add_patient.html')

# ---------- Diagnosis ----------

@app.route('/diagnosis', methods=['GET', 'POST'])
@admin_required
def diagnosis():
    conn = get_mysql_connection()
    cursor = conn.cursor(dictionary=True)

    # Patients for dropdown
    cursor.execute("SELECT Patient_ID, Name FROM PATIENT ORDER BY Name")
    patients = cursor.fetchall()

    if request.method == 'POST':
        patient_id = request.form.get('patient_id')
        symptoms = request.form.get('symptoms')
        disease = request.form.get('disease')
        prescription = request.form.get('prescription')
        diagnosis_text = request.form.get('diagnosis_text')

        insert_query = """
            INSERT INTO DIAGNOSIS (Patient_ID, Symptoms, Disease, Prescription, Diagnosis_Text, Diagnosis_Date)
            VALUES (%s, %s, %s, %s, %s, %s)
        """
        cursor.execute(insert_query, (
            patient_id,
            symptoms,
            disease,
            prescription,
            diagnosis_text,
            datetime.now()
        ))
        conn.commit()

        # Get new Diagnosis_ID just inserted in MySQL
        diagnosis_id = cursor.lastrowid

        # --------- Save copy into MongoDB ---------
        mongo_db = get_mongo_db()
        if mongo_db is not None:
            mongo_db.medical_reports.insert_one({
                "patient_id": int(patient_id),
                "diagnosis_id": int(diagnosis_id),
                "symptoms": symptoms,
                "disease": disease,
                "prescription": prescription,
                "diagnosis_text": diagnosis_text,
                "diagnosis_date": datetime.now()
            })
        # ------------------------------------------

        flash('Diagnosis added and bill generated.', 'success')
        cursor.close()
        conn.close()
        return redirect(url_for('diagnosis'))

    # List recent diagnoses from MySQL
    cursor.execute("""
        SELECT d.Diagnosis_ID,
               d.Patient_ID,
               d.Symptoms,
               d.Disease,
               d.Prescription,
               d.Diagnosis_Text,
               d.Diagnosis_Date,
               p.Name
        FROM DIAGNOSIS d
        JOIN PATIENT p ON d.Patient_ID = p.Patient_ID
        ORDER BY d.Diagnosis_ID DESC
    """)
    diagnoses = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('diagnosis.html', patients=patients, diagnoses=diagnoses)

# ---------- Reports (Mongo + MySQL bills) ----------

@app.route('/reports')
@admin_required
def reports():
    # MongoDB: Medical reports only
    mongo_db = get_mongo_db()
    medical_reports = []
    if mongo_db is not None:
        medical_reports = list(
            mongo_db.medical_reports.find().sort("diagnosis_date", -1)
        )

    # No bills here now
    return render_template(
        'reports.html',
        medical_reports=medical_reports
    )

# ---------- Bills list ----------

@app.route('/bills')
@admin_required
def bills():
    conn = get_mysql_connection()
    cursor = conn.cursor(dictionary=True)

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
        FROM BILL b
        JOIN PATIENT p ON b.Patient_ID = p.Patient_ID
        ORDER BY b.BillID ASC
    """
    cursor.execute(query)
    bills = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('bill.html', bills=bills)

# ---------- Mark bill as paid ----------

@app.route('/bills/<int:bill_id>/mark_paid', methods=['POST'])
@admin_required
def mark_paid(bill_id):
    payment_mode = request.form.get('payment_mode', 'Cash')

    conn = get_mysql_connection()
    cursor = conn.cursor()

    update_query = """
        UPDATE BILL
        SET PaymentStatus = %s,
            PaymentMode = %s,
            PaymentDate = %s
        WHERE BillID = %s
    """
    cursor.execute(update_query, ('Paid', payment_mode, datetime.now(), bill_id))
    conn.commit()

    cursor.close()
    conn.close()

    flash(f'Bill {bill_id} marked as Paid.', 'success')
    return redirect(url_for('bills'))

# ---------- Bill PDF route ----------

@app.route('/bills/<int:bill_id>/pdf')
@admin_required
def bill_pdf(bill_id):
    conn = get_mysql_connection()
    cursor = conn.cursor(dictionary=True)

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
        FROM BILL b
        JOIN PATIENT p ON b.Patient_ID = p.Patient_ID
        WHERE b.BillID = %s
    """
    cursor.execute(query, (bill_id,))
    bill = cursor.fetchone()

    cursor.close()
    conn.close()

    if not bill:
        flash(f'Bill {bill_id} not found.', 'error')
        return redirect(url_for('bills'))

    # Render HTML from template
    html = render_template('bill_pdf.html', bill=bill)

    # Generate PDF bytes
    pdf = pdfkit.from_string(html, False, configuration=PDFKIT_CONFIG)

    # Return as downloadable PDF
    response = make_response(pdf)
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = f'attachment; filename=Bill_{bill_id}.pdf'
    return response

# ---------- Main ----------

if __name__ == '__main__':
    app.run(debug=True)
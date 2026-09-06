from flask import Flask, render_template, request, redirect, url_for, flash
import mysql.connector
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'your_secret_key_here'  # change to something random

# ---------- MySQL connection helper ----------

def get_mysql_connection():
    return mysql.connector.connect(
        host='localhost',
        user='root',
        password='Vikram@220057',   # TODO: change
        database='health_system'
    )

# ---------- Home ----------

@app.route('/')
def index():
    return render_template('index.html')

# ---------- Patients ----------

@app.route('/patients')
def patients():
    conn = get_mysql_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM PATIENT ORDER BY PatientID DESC")
    patients = cursor.fetchall()

    cursor.close()
    conn.close()
    return render_template('patients.html', patients=patients)


@app.route('/addpatient', methods=['GET', 'POST'])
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
            INSERT INTO PATIENT (PatientName, Age, Gender, Phone, Address)
            VALUES (%s, %s, %s, %s, %s)
        """
        cursor.execute(insert_query, (name, age, gender, phone, address))
        conn.commit()

        cursor.close()
        conn.close()

        flash('Patient added successfully.', 'success')
        return redirect(url_for('patients'))

    return render_template('addpatient.html')

# ---------- Diagnosis ----------

@app.route('/diagnosis', methods=['GET', 'POST'])
def diagnosis():
    conn = get_mysql_connection()
    cursor = conn.cursor(dictionary=True)

    # Patients for dropdown
    cursor.execute("SELECT PatientID, PatientName FROM PATIENT ORDER BY PatientName")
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

        flash('Diagnosis added and bill generated.', 'success')
        cursor.close()
        conn.close()
        return redirect(url_for('diagnosis'))

    # List recent diagnoses
    cursor.execute("""
        SELECT d.Diagnosis_ID,
               d.Patient_ID,
               d.Symptoms,
               d.Disease,
               d.Prescription,
               d.Diagnosis_Text,
               d.Diagnosis_Date,
               p.PatientName
        FROM DIAGNOSIS d
        JOIN PATIENT p ON d.Patient_ID = p.Patient_ID
        ORDER BY d.Diagnosis_ID DESC
    """)
    diagnoses = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('diagnosis.html', patients=patients, diagnoses=diagnoses)

# ---------- Reports (based on DIAGNOSIS for now) ----------

@app.route('/reports')
def reports():
    conn = get_mysql_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT d.Diagnosis_ID,
               d.Patient_ID,
               d.Symptoms,
               d.Disease,
               d.Prescription,
               d.Diagnosis_Text,
               d.Diagnosis_Date,
               p.PatientName
        FROM DIAGNOSIS d
        JOIN PATIENT p ON d.Patient_ID = p.Patient_ID
        ORDER BY d.Diagnosis_ID DESC
    """)
    diagnoses = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('reports.html', diagnoses=diagnoses)

# ---------- Bills list ----------

@app.route('/bills')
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
            p.PatientName,
            p.Age,
            p.Gender
        FROM BILL b
        JOIN PATIENT p ON b.Patient_ID = p.Patient_ID
        ORDER BY b.BillID DESC
    """
    cursor.execute(query)
    bills = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('bills.html', bills=bills)

# ---------- Mark bill as paid ----------

@app.route('/bills/<int:bill_id>/mark_paid', methods=['POST'])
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

# ---------- Placeholder Bill PDF route ----------

@app.route('/bills/<int:bill_id>/pdf')
def bill_pdf(bill_id):
    flash(f'PDF generation for Bill {bill_id} not implemented yet.', 'error')
    return redirect(url_for('bills'))

# ---------- Main ----------

if __name__ == '__main__':
    app.run(debug=True)
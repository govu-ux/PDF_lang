from flask import Flask, render_template, request, redirect, url_for, session, send_from_directory
from werkzeug.utils import secure_filename
import os, sqlite3
from datetime import datetime
from hashlib import sha256
from PyPDF2 import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from io import BytesIO

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
TRANSLATED_FOLDER = os.path.join(BASE_DIR, 'static', 'translated')
DB_PATH = os.path.join(BASE_DIR, 'database.db')

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(TRANSLATED_FOLDER, exist_ok=True)

app = Flask(__name__)
app.secret_key = 'supersecretkey'

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY, user_id INTEGER, original_file TEXT, translated_file TEXT, timestamp TEXT)')
    conn.commit()
    conn.close()

init_db()

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/signup', methods=['GET','POST'])
def signup():
    if request.method=='POST':
        username = request.form['username']
        password = sha256(request.form['password'].encode()).hexdigest()
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        try:
            c.execute('INSERT INTO users (username,password) VALUES (?,?)',(username,password))
            conn.commit()
            conn.close()
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            conn.close()
            return render_template('signup.html', error='Username exists')
    return render_template('signup.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method=='POST':
        username = request.form['username']
        password = sha256(request.form['password'].encode()).hexdigest()
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('SELECT id FROM users WHERE username=? AND password=?',(username,password))
        user = c.fetchone()
        conn.close()
        if user:
            session['user_id'] = user[0]
            session['username'] = username
            return redirect(url_for('dashboard'))
        return render_template('login.html', error='Invalid credentials')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('dashboard.html', username=session['username'])

@app.route('/upload', methods=['GET','POST'])
def upload():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    if request.method=='POST':
        file = request.files['pdf']
        if file and file.filename.endswith('.pdf'):
            filename = secure_filename(file.filename)
            user_folder = os.path.join(UPLOAD_FOLDER,str(session['user_id']))
            translated_folder = os.path.join(TRANSLATED_FOLDER,str(session['user_id']))
            os.makedirs(user_folder, exist_ok=True)
            os.makedirs(translated_folder, exist_ok=True)
            filepath = os.path.join(user_folder,filename)
            file.save(filepath)

            # Create translated PDF
            translated_filename = 'translated_'+filename
            translated_path = os.path.join(translated_folder,translated_filename)

            reader = PdfReader(filepath)
            writer = PdfWriter()

            for page in reader.pages:
                text = page.extract_text() or ''
                # Create a new PDF page with ReportLab
                packet = BytesIO()
                c = canvas.Canvas(packet, pagesize=(page.mediabox.width, page.mediabox.height))
                c.setFont("Helvetica", 12)
                c.drawString(50, page.mediabox.height - 50, "Translated:")
                text_lines = text.splitlines()
                y = page.mediabox.height - 70
                for line in text_lines:
                    c.drawString(50, y, line)
                    y -= 15
                    if y < 50:
                        c.showPage()
                        y = page.mediabox.height - 50
                c.save()
                packet.seek(0)
                new_pdf = PdfReader(packet)
                writer.add_page(new_pdf.pages[0])

            with open(translated_path,'wb') as f:
                writer.write(f)

            # Save history
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute('INSERT INTO history (user_id,original_file,translated_file,timestamp) VALUES (?,?,?,?)',
                      (session['user_id'], filename, translated_filename, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
            conn.commit()
            conn.close()
            return redirect(url_for('history'))

    return render_template('upload.html')

@app.route('/history')
def history():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('SELECT original_file,translated_file,timestamp FROM history WHERE user_id=? ORDER BY id DESC',(session['user_id'],))
    rows = c.fetchall()
    conn.close()
    return render_template('history.html', rows=rows)

@app.route('/download/<folder>/<filename>')
def download(folder, filename):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    if folder=='uploads':
        path = os.path.join(UPLOAD_FOLDER,str(session['user_id']))
    elif folder=='translated':
        path = os.path.join(TRANSLATED_FOLDER,str(session['user_id']))
    else:
        return 'Invalid folder',404
    return send_from_directory(path,filename,as_attachment=True)

if __name__=='__main__':
    app.run(debug=True)

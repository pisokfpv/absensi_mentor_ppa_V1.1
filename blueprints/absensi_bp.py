from flask import Blueprint, render_template, request, redirect, url_for, session, flash, send_file
import sqlite3, os
from werkzeug.utils import secure_filename
from datetime import datetime
import pandas as pd

absensi_bp = Blueprint('absensi', __name__)

DATABASE = 'database/absensi.db'
UPLOAD_FOLDER = 'static/uploads'

# Ensure upload folder exists
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

@absensi_bp.route('/')
def index():
    return redirect(url_for('absensi.login'))

@absensi_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE username = ? AND password = ?', (username, password)).fetchone()
        conn.close()
        if user:
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            session['foto_profil'] = user['foto_profil']  # supaya bisa digunakan di seluruh halaman
            if user['role'] == 'admin':
                return redirect(url_for('absensi.dashboard'))
            else:
                return redirect(url_for('absensi.absen'))
        else:
            return render_template('login.html', error='Username atau password salah.')
    return render_template('login.html')

from flask import render_template, request, session, redirect, url_for, send_file
from datetime import datetime
import sqlite3
import pandas as pd
import io

@absensi_bp.route('/dashboard', methods=['GET'])
def dashboard():
    if 'username' not in session:
        return redirect(url_for('login'))

    conn = sqlite3.connect('database/absensi.db')
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Ambil semua guru
    cursor.execute("SELECT id, username FROM users WHERE role='guru'")
    daftar_guru = cursor.fetchall()

    # Ambil parameter filter dari URL
    guru = request.args.get('guru')
    tanggal_mulai = request.args.get('tanggal_mulai')
    tanggal_akhir = request.args.get('tanggal_akhir')

    query = '''
        SELECT absensi.*, users.username FROM absensi
        JOIN users ON absensi.user_id = users.id
        WHERE 1=1
    '''
    params = []

    if guru:
        query += ' AND users.username = ?'
        params.append(guru)
    
    if tanggal_mulai:
        query += ' AND DATE(absensi.tanggal) >= ?'
        params.append(tanggal_mulai)
    if tanggal_akhir:
        query += ' AND DATE(absensi.tanggal) <= ?'
        params.append(tanggal_akhir)

    query += ' ORDER BY absensi.tanggal DESC'
    cursor.execute(query, params)
    absensi = cursor.fetchall()

    # Data grafik
    grafik_label = []
    grafik_data = []

    if guru:
        cursor.execute('''
            SELECT tanggal, COUNT(*) as jumlah FROM absensi
            JOIN users ON absensi.user_id = users.id
            WHERE users.username = ?
            GROUP BY tanggal
            ORDER BY tanggal
        ''', (guru,))
        grafik_rows = cursor.fetchall()
        grafik_label = [row['tanggal'] for row in grafik_rows]
        grafik_data = [row['jumlah'] for row in grafik_rows]

    # Ambil semua user untuk manajemen akun
    cursor.execute('SELECT * FROM users')
    users = cursor.fetchall()

    conn.close()

    return render_template('dashboard.html',
                           absensi=absensi,
                           daftar_guru=daftar_guru,
                           grafik_label=grafik_label,
                           grafik_data=grafik_data,
                           users=users)


from flask import request

@absensi_bp.route('/riwayat/<int:user_id>')
def riwayat_per_guru(user_id):
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')

    conn = get_db_connection()
    guru = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()

    query = 'SELECT * FROM absensi WHERE user_id = ?'
    params = [user_id]

    if start_date and end_date:
        query += ' AND tanggal BETWEEN ? AND ?'
        params.extend([start_date, end_date])
    elif start_date:
        query += ' AND tanggal >= ?'
        params.append(start_date)
    elif end_date:
        query += ' AND tanggal <= ?'
        params.append(end_date)

    query += ' ORDER BY tanggal DESC'
    riwayat = conn.execute(query, params).fetchall()
    conn.close()

    return render_template('riwayat_per_guru.html', guru=guru, riwayat=riwayat)

from flask import send_file
import pandas as pd
import io

@absensi_bp.route('/export_excel/<int:user_id>')
def export_excel_guru(user_id):
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')

    conn = get_db_connection()
    query = '''
        SELECT tanggal, status, foto_masuk, foto_pulang 
        FROM absensi 
        WHERE user_id = ?
    '''
    params = [user_id]

    if start_date and end_date:
        query += ' AND tanggal BETWEEN ? AND ?'
        params.extend([start_date, end_date])
    elif start_date:
        query += ' AND tanggal >= ?'
        params.append(start_date)
    elif end_date:
        query += ' AND tanggal <= ?'
        params.append(end_date)

    query += ' ORDER BY tanggal DESC'

    df = pd.read_sql_query(query, conn, params=params)
    guru = conn.execute('SELECT username FROM users WHERE id = ?', (user_id,)).fetchone()
    conn.close()

    # Buat file Excel di memori (RAM) menggunakan BytesIO
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False, sheet_name='Riwayat Absensi')
    output.seek(0)

    filename = f"riwayat_{guru['username']}.xlsx"

    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=filename
    )



@absensi_bp.route('/absen', methods=['GET', 'POST'])
def absen():
    if 'user_id' not in session or session['role'] != 'guru':
        return redirect(url_for('absensi.login'))

    conn = get_db_connection()
    user_id = session['user_id']
    username = session.get('username', 'guru')
    today = datetime.now().strftime('%Y-%m-%d')

    # Cek apakah absensi hari ini sudah ada
    absensi = conn.execute(
        'SELECT * FROM absensi WHERE user_id = ? AND tanggal = ?',
        (user_id, today)
    ).fetchone()

    if request.method == 'POST':
        status = request.form.get('status')
        foto_masuk = request.files.get('foto_masuk')
        foto_pulang = request.files.get('foto_pulang')

        now = datetime.now()
        bulan_folder = now.strftime('%Y-%m')
        upload_folder = os.path.join('static', 'uploads', bulan_folder)
        os.makedirs(upload_folder, exist_ok=True)
        timestamp = now.strftime('%Y-%m-%d_%H-%M')

        foto_masuk_path = None
        foto_pulang_path = None

        if foto_masuk and foto_masuk.filename:
            filename_masuk = secure_filename(f"masuk_{username}_{timestamp}.jpg")
            foto_masuk_path = f"{bulan_folder}/{filename_masuk}"
            foto_masuk.save(os.path.join(upload_folder, filename_masuk))

        if foto_pulang and foto_pulang.filename:
            filename_pulang = secure_filename(f"pulang_{username}_{timestamp}.jpg")
            foto_pulang_path = f"{bulan_folder}/{filename_pulang}"
            foto_pulang.save(os.path.join(upload_folder, filename_pulang))

        if not absensi:
            # Pertama kali absen hari ini
            conn.execute('''
                INSERT INTO absensi (user_id, nama, tanggal, status, foto_masuk, foto_pulang)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (user_id, username, today, status, foto_masuk_path, foto_pulang_path))
        else:
            # Update absensi hari ini
            if foto_pulang_path:
                conn.execute('''
                    UPDATE absensi SET foto_pulang = ?, status = ?
                    WHERE id = ?
                ''', (foto_pulang_path, status, absensi['id']))
            elif foto_masuk_path:
                conn.execute('''
                    UPDATE absensi SET foto_masuk = ?, status = ?
                    WHERE id = ?
                ''', (foto_masuk_path, status, absensi['id']))
            else:
                flash("Harap upload setidaknya satu foto.")
                return redirect(url_for('absensi.absen'))

        conn.commit()
        conn.close()
        flash("Absensi berhasil diperbarui.")
        return redirect(url_for('absensi.absen'))

    
    user_data = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    return render_template('absen.html', absensi=absensi, user_data=user_data)




@absensi_bp.route('/export_excel')
def export_excel():
    guru = request.args.get('guru')
    tanggal_mulai = request.args.get('tanggal_mulai')
    tanggal_akhir = request.args.get('tanggal_akhir')

    conn = sqlite3.connect('database/absensi.db')
    cursor = conn.cursor()

    query = '''
        SELECT absensi.nama, users.username AS guru, absensi.tanggal, absensi.status
        FROM absensi
        JOIN users ON absensi.user_id = users.id
        WHERE 1=1
    '''
    params = []

    if guru:
        query += ' AND users.username = ?'
        params.append(guru)
    
    if tanggal_mulai:
        query += ' AND DATE(absensi.tanggal) >= ?'
        params.append(tanggal_mulai)
    if tanggal_akhir:
        query += ' AND DATE(absensi.tanggal) <= ?'
        params.append(tanggal_akhir)

    cursor.execute(query, params)
    data = cursor.fetchall()
    df = pd.DataFrame(data, columns=['Nama', 'Guru', 'Tanggal', 'Status'])

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False, sheet_name='Absensi')
    output.seek(0)

    conn.close()
    return send_file(output,
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                     as_attachment=True,
                     download_name='riwayat_absensi.xlsx')


@absensi_bp.route('/tambah_user', methods=['POST'])
def tambah_user():
    db = get_db_connection()
    username = request.form['username']
    password = request.form['password']
    role = request.form['role']
    kategori = request.form['kategori']

    # Validasi input
    if not username or not password or not role:
        flash("Semua field harus diisi.")
        return redirect(url_for('absensi.dashboard'))

    # Simpan ke database
    db.execute('INSERT INTO users (username, password, role, kategori) VALUES (?, ?, ?, ?)',
               (username, password, role, kategori))
    db.commit()

    flash("User berhasil ditambahkan.")
    return redirect(url_for('absensi.dashboard'))

@absensi_bp.route('/logout', methods=['POST'])
def logout():
    if 'user_id' in session:
        session.clear()
    return redirect(url_for('absensi.login'))

@absensi_bp.route('/guru/kategori')
def daftar_guru_per_kategori(kategori):
    conn = get_db_connection()
    guru_list = conn.execute('SELECT * FROM users WHERE role = "guru" AND kategori = ?', (kategori,)).fetchall()
    conn.close()
    return render_template('guru_per_kategori.html', guru_list=guru_list, kategori=kategori)

@absensi_bp.route('/absensi/filter', methods=['GET'])
def filter_absensi():
    kategori = request.args.get('kategori')
    conn = get_db_connection()
    absensi = conn.execute('''
        SELECT a.*, u.kategori 
        FROM absensi a
        JOIN users u ON a.user_id = u.id
        WHERE u.kategori = ?
    ''', (kategori,)).fetchall()
    conn.close()
    return render_template('absensi_filtered.html', absensi=absensi, kategori=kategori)

@absensi_bp.route('/edit_user/<int:user_id>', methods=['GET', 'POST'])
def edit_user(user_id):
    conn = get_db_connection()
    user = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        role = request.form['role']
        kategori = request.form['kategori']

        conn.execute('''
            UPDATE users SET username = ?, password = ?, role = ?, kategori = ?
            WHERE id = ?
        ''', (username, password, role, kategori, user_id))
        conn.commit()
        conn.close()
        flash("User berhasil diperbarui.")
        return redirect(url_for('absensi.dashboard'))

    conn.close()
    return render_template('edit_user.html', user=user)

@absensi_bp.route('/hapus_user/<int:user_id>')
def hapus_user(user_id):
    conn = get_db_connection()
    conn.execute('DELETE FROM users WHERE id = ?', (user_id,))
    conn.commit()
    conn.close()
    flash("User berhasil dihapus.")
    return redirect(url_for('absensi.dashboard'))

@absensi_bp.route('/download_foto/<path:foto>')
def download_foto(foto):
    foto_path = os.path.join('static', 'uploads', foto)
    if os.path.exists(foto_path):
        return send_file(foto_path, as_attachment=True)
    else:
        flash("File tidak ditemukan.")
        return redirect(url_for('absensi.dashboard'))

@absensi_bp.route('/hapus_foto', methods=['POST'])
def hapus_foto():
    foto = request.form['foto']
    absensi_id = request.form['id']

    foto_path = os.path.join('static', 'uploads', foto)
    conn = get_db_connection()
    if os.path.exists(foto_path):
        try:
            os.remove(foto_path)

            # Update DB: kosongkan kolom foto
            conn.execute('UPDATE absensi SET foto = NULL WHERE id = ?', (absensi_id,))
            conn.commit()
            flash("Foto berhasil dihapus.")
        except Exception as e:
            flash(f"Gagal menghapus foto: {e}")
    else:
        flash("Foto tidak ditemukan.")

    conn.close()
    return redirect(url_for('absensi.dashboard'))

from werkzeug.utils import secure_filename
import os

@absensi_bp.route('/profil', methods=['GET', 'POST'])
def profil():
    if 'user_id' not in session:
        return redirect(url_for('absensi.login'))

    user_id = session['user_id']
    conn = get_db_connection()
    user = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()

    if request.method == 'POST':
        file = request.files.get('foto_profil')
        if file and file.filename:
            folder = os.path.join('static', 'foto_profil')
            os.makedirs(folder, exist_ok=True)
            filename = secure_filename(f"{session['username']}_profil.jpg")
            path = os.path.join(folder, filename)
            file.save(path)
            # simpan path relatif di database
            relative_path = f"foto_profil/{filename}"
            conn.execute('UPDATE users SET foto_profil = ? WHERE id = ?', (relative_path, user_id))
            conn.commit()
            session['foto_profil'] = relative_path  # Simpan juga di session
            flash('Foto profil berhasil diupdate.')

    conn.close()
    return render_template('profil.html', user=user)


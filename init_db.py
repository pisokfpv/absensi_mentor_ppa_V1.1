import sqlite3
import os

DATABASE = 'database/absensi.db'

# Pastikan foldernya ada
os.makedirs('database', exist_ok=True)

conn = sqlite3.connect(DATABASE)
cursor = conn.cursor()

# Buat tabel users
cursor.execute('''
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin', 'guru')),
    kategori TEXT
)
''')


# Buat tabel absensi
cursor.execute('''
CREATE TABLE IF NOT EXISTS absensi (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    nama TEXT,
    tanggal TEXT,
    status TEXT,
    foto_masuk TEXT,
    foto_pulang TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id)
)
''')

# Insert 1 admin default
cursor.execute('''
INSERT OR IGNORE INTO users (username, password, role, kategori)
VALUES ('admin', 'admin123', 'admin', NULL)
''')

conn.commit()
conn.close()

print('Database berhasil diinisialisasi.')

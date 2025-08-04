import sqlite3

conn = sqlite3.connect('database/absensi.db')
conn.execute('ALTER TABLE users ADD COLUMN foto_profil TEXT')

conn.commit()
conn.close()

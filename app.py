
from flask import Flask
from blueprints.absensi_bp import absensi_bp

app = Flask(__name__)
app.secret_key = 'rahasia'
app.register_blueprint(absensi_bp)

if __name__ == '__main__':
    app.run(debug=True)

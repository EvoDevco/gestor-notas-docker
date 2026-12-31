import os
import secrets
import psycopg2
from functools import wraps
from flask import Flask, request, jsonify
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
CORS(app)

def get_db_connection():
    conn = psycopg2.connect(
        host=os.environ.get("DB_HOST", "db"),
        database=os.environ.get("DB_NAME", "notas_db"),
        user=os.environ.get("DB_USER", "usuario"),
        password=os.environ.get("DB_PASSWORD", "secreto")
    )
    return conn

def init_db():
    conn = get_db_connection()
    cur = conn.cursor()

    # 1. Tabla de usuarios
    cur.execute("""
        CREATE TABLE IF NOT EXISTS usuarios (
            id SERIAL PRIMARY KEY,
            username VARCHAR(50) UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        );
    """)

    # 2. Tabla de sesiones (guarda el token único de cada usuario)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sesiones (
            token VARCHAR(64) PRIMARY KEY,
            usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE
        );
    """)

    # 3. Tabla de notas vinculada al usuario (Foreign Key)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS notas (
            id SERIAL PRIMARY KEY,
            texto TEXT NOT NULL,
            usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE
        );
    """)

    conn.commit()
    cur.close()
    conn.close()

# Decorador para proteger rutas y obtener el usuario_id del token
def require_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return jsonify({"error": "No autorizado. Inicia sesión."}), 401

        token = auth_header.split(" ", 1)[1]
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT usuario_id FROM sesiones WHERE token = %s;", (token,))
        fila = cur.fetchone()
        cur.close()
        conn.close()

        if not fila:
            return jsonify({"error": "Sesión inválida o expirada."}), 401

        # Guardamos el ID del usuario logueado en la petición actual
        request.usuario_id = fila[0]
        return f(*args, **kwargs)
    return decorated

# --- REGISTRO DE USUARIO ---
@app.route("/api/register", methods=["POST"])
def register():
    datos = request.get_json() or {}
    username = datos.get("usuario", "").strip()
    password = datos.get("password", "")

    if len(username) < 3 or len(password) < 4:
        return jsonify({"error": "El usuario debe tener al menos 3 caracteres y la contraseña 4."}), 400

    password_hash = generate_password_hash(password)

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO usuarios (username, password_hash) VALUES (%s, %s) RETURNING id;",
            (username, password_hash)
        )
        usuario_id = cur.fetchone()[0]

        # Creamos sesión automáticamente al registrarse
        token = secrets.token_hex(32)
        cur.execute(
            "INSERT INTO sesiones (token, usuario_id) VALUES (%s, %s);",
            (token, usuario_id)
        )
        conn.commit()
    except psycopg2.IntegrityError:
        conn.rollback()
        cur.close()
        conn.close()
        return jsonify({"error": "Ese nombre de usuario ya existe."}), 409

    cur.close()
    conn.close()
    return jsonify({"token": token, "usuario": username}), 201

# --- LOGIN ---
@app.route("/api/login", methods=["POST"])
def login():
    datos = request.get_json() or {}
    username = datos.get("usuario", "").strip()
    password = datos.get("password", "")

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, password_hash FROM usuarios WHERE username = %s;",
        (username,)
    )
    fila = cur.fetchone()

    if not fila or not check_password_hash(fila[1], password):
        cur.close()
        conn.close()
        return jsonify({"error": "Usuario o contraseña incorrectos."}), 401

    usuario_id = fila[0]
    token = secrets.token_hex(32)
    cur.execute(
        "INSERT INTO sesiones (token, usuario_id) VALUES (%s, %s);",
        (token, usuario_id)
    )
    conn.commit()
    cur.close()
    conn.close()

    return jsonify({"token": token, "usuario": username})

# --- LOGOUT (borra el token de la BD) ---
@app.route("/api/logout", methods=["POST"])
def logout():
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1]
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("DELETE FROM sesiones WHERE token = %s;", (token,))
        conn.commit()
        cur.close()
        conn.close()
    return jsonify({"mensaje": "Sesión cerrada"})

# 1. OBTENER SOLO las notas del usuario logueado (GET)
@app.route("/api/notas", methods=["GET"])
@require_auth
def obtener_notas():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, texto FROM notas WHERE usuario_id = %s ORDER BY id DESC;",
        (request.usuario_id,)
    )
    filas = cur.fetchall()
    cur.close()
    conn.close()

    notas = [{"id": f[0], "texto": f[1]} for f in filas]
    return jsonify(notas)

# 2. CREAR nota vinculada al usuario logueado (POST)
@app.route("/api/notas", methods=["POST"])
@require_auth
def crear_nota():
    datos = request.get_json() or {}
    texto_nota = datos.get("texto", "").strip()

    if not texto_nota:
        return jsonify({"error": "La nota no puede estar vacía"}), 400

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO notas (texto, usuario_id) VALUES (%s, %s) RETURNING id;",
        (texto_nota, request.usuario_id)
    )
    nuevo_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()

    return jsonify({"id": nuevo_id, "texto": texto_nota}), 201

# 3. EDITAR nota solo si pertenece al usuario logueado (PUT)
@app.route("/api/notas/<int:nota_id>", methods=["PUT"])
@require_auth
def editar_nota(nota_id):
    datos = request.get_json() or {}
    nuevo_texto = datos.get("texto", "").strip()

    if not nuevo_texto:
        return jsonify({"error": "La nota no puede estar vacía"}), 400

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        "UPDATE notas SET texto = %s WHERE id = %s AND usuario_id = %s RETURNING id;",
        (nuevo_texto, nota_id, request.usuario_id)
    )
    fila = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()

    if not fila:
        return jsonify({"error": "Nota no encontrada"}), 404

    return jsonify({"id": nota_id, "texto": nuevo_texto})

# 4. ELIMINAR nota solo si pertenece al usuario logueado (DELETE)
@app.route("/api/notas/<int:nota_id>", methods=["DELETE"])
@require_auth
def eliminar_nota(nota_id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM notas WHERE id = %s AND usuario_id = %s RETURNING id;",
        (nota_id, request.usuario_id)
    )
    fila = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()

    if not fila:
        return jsonify({"error": "Nota no encontrada"}), 404

    return jsonify({"mensaje": "Nota eliminada", "id": nota_id})

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000)
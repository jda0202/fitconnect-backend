from flask import Flask, request, jsonify
from flask_cors import CORS
import pymysql
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv
import os

load_dotenv()

app = Flask(__name__)
CORS(app)  # Permite conexión desde el frontend HTML

# ── CONFIGURACIÓN BASE DE DATOS ───────────────────────────────
app.config['MYSQL_HOST']     = os.getenv('MYSQL_HOST', 'localhost')
app.config['MYSQL_USER']     = os.getenv('MYSQL_USER', 'root')
app.config['MYSQL_PASSWORD'] = os.getenv('MYSQL_PASSWORD', '')
app.config['MYSQL_DB']       = os.getenv('MYSQL_DB', 'fitconnect')
app.config['SECRET_KEY']     = os.getenv('SECRET_KEY', 'clave_secreta')

def get_connection():
    return pymysql.connect(
        host=app.config['MYSQL_HOST'],
        user=app.config['MYSQL_USER'],
        password=app.config['MYSQL_PASSWORD'],
        database=app.config['MYSQL_DB'],
        cursorclass=pymysql.cursors.Cursor
    )

# ── HELPER ────────────────────────────────────────────────────
def query(sql, params=(), one=False, commit=False):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(sql, params)

    result = None

    if commit:
        conn.commit()
        result = cur.lastrowid
    else:
        rows = cur.fetchall()

        if cur.description:
            cols = [col[0] for col in cur.description]
            rows = [dict(zip(cols, row)) for row in rows]
            result = rows[0] if (one and rows) else rows

    cur.close()
    conn.close()
    return result

# ─────────────────────────────────────────────────────────────
# AUTH
# ─────────────────────────────────────────────────────────────

@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    email    = data.get('email', '').strip()
    password = data.get('password', '')

    if not email or not password:
        return jsonify({'error': 'Email y contraseña requeridos'}), 400

    user = query('SELECT * FROM usuarios WHERE email = %s', (email,), one=True)

    if not user or not check_password_hash(user['password'], password):
        return jsonify({'error': 'Credenciales incorrectas'}), 401

    if user['estado'] == 'Inactivo':
        return jsonify({'error': 'Cuenta inactiva'}), 403

    return jsonify({
        'mensaje': 'Login exitoso',
        'usuario': {
            'id':     user['id'],
            'nombre': user['nombre'],
            'email':  user['email'],
            'rol':    user['rol']
        }
    })


@app.route('/api/registro', methods=['POST'])
def registro():
    data = request.get_json()
    nombre   = data.get('nombre', '').strip()
    email    = data.get('email', '').strip()
    password = data.get('password', '')
    rol      = data.get('rol', 'cliente')

    if not nombre or not email or not password:
        return jsonify({'error': 'Todos los campos son requeridos'}), 400

    if rol not in ('cliente', 'gimnasio'):
        return jsonify({'error': 'Rol inválido'}), 400

    existe = query('SELECT id FROM usuarios WHERE email = %s', (email,), one=True)
    if existe:
        return jsonify({'error': 'El email ya está registrado'}), 409

    hashed = generate_password_hash(password)
    nuevo_id = query(
        'INSERT INTO usuarios (nombre, email, password, rol) VALUES (%s, %s, %s, %s)',
        (nombre, email, hashed, rol), commit=True
    )

    return jsonify({
        'mensaje': 'Registro exitoso',
        'usuario': {'id': nuevo_id, 'nombre': nombre, 'email': email, 'rol': rol}
    }), 201


# ─────────────────────────────────────────────────────────────
# GIMNASIOS
# ─────────────────────────────────────────────────────────────

@app.route('/api/gimnasios', methods=['GET'])
def get_gimnasios():
    ciudad   = request.args.get('ciudad', '')
    objetivo = request.args.get('objetivo', '')
    precio   = request.args.get('precio', '')

    sql    = 'SELECT * FROM gimnasios WHERE 1=1'
    params = []

    if ciudad:
        sql += ' AND ciudad LIKE %s'
        params.append(f'%{ciudad}%')
    if objetivo:
        sql += ' AND objetivo = %s'
        params.append(objetivo)
    if precio:
        sql += ' AND precio_base <= %s'
        params.append(int(precio))

    gimnasios = query(sql, params)

    for g in gimnasios:
        g['planes'] = query(
            'SELECT id, nombre, precio FROM planes WHERE gimnasio_id = %s',
            (g['id'],)
        )

    return jsonify(gimnasios)


@app.route('/api/gimnasios/<int:gid>', methods=['GET'])
def get_gimnasio(gid):
    g = query('SELECT * FROM gimnasios WHERE id = %s', (gid,), one=True)
    if not g:
        return jsonify({'error': 'Gimnasio no encontrado'}), 404
    g['planes'] = query('SELECT * FROM planes WHERE gimnasio_id = %s', (gid,))
    return jsonify(g)


@app.route('/api/gimnasios', methods=['POST'])
def crear_gimnasio():
    data = request.get_json()
    campos = ['nombre', 'ciudad', 'precio_base', 'objetivo', 'emoji']
    for c in campos:
        if not data.get(c):
            return jsonify({'error': f'Campo {c} requerido'}), 400

    nuevo_id = query(
        '''INSERT INTO gimnasios (nombre, ciudad, precio_base, objetivo, emoji, usuario_id)
           VALUES (%s, %s, %s, %s, %s, %s)''',
        (data['nombre'], data['ciudad'], data['precio_base'],
         data['objetivo'], data['emoji'], data.get('usuario_id')),
        commit=True
    )
    return jsonify({'mensaje': 'Gimnasio creado', 'id': nuevo_id}), 201


# ─────────────────────────────────────────────────────────────
# RUTINAS
# ─────────────────────────────────────────────────────────────

@app.route('/api/rutinas', methods=['GET'])
def get_rutinas():
    nivel      = request.args.get('nivel', '')
    gimnasio   = request.args.get('gimnasio_id', '')

    sql    = 'SELECT * FROM rutinas WHERE 1=1'
    params = []

    if nivel:
        sql += ' AND nivel = %s'
        params.append(nivel)
    if gimnasio:
        sql += ' AND gimnasio_id = %s'
        params.append(int(gimnasio))

    rutinas = query(sql, params)

    for r in rutinas:
        r['ejercicios'] = query(
            'SELECT nombre, series, descanso FROM ejercicios WHERE rutina_id = %s',
            (r['id'],)
        )
        r['musculos'] = [
            m['musculo'] for m in
            query('SELECT musculo FROM musculos_rutina WHERE rutina_id = %s', (r['id'],))
        ]
        r['gimnasio'] = query(
            'SELECT id, nombre, emoji FROM gimnasios WHERE id = %s',
            (r['gimnasio_id'],), one=True
        )

    return jsonify(rutinas)


@app.route('/api/rutinas/<int:rid>', methods=['GET'])
def get_rutina(rid):
    r = query('SELECT * FROM rutinas WHERE id = %s', (rid,), one=True)
    if not r:
        return jsonify({'error': 'Rutina no encontrada'}), 404
    r['ejercicios'] = query('SELECT * FROM ejercicios WHERE rutina_id = %s', (rid,))
    r['musculos']   = [m['musculo'] for m in query('SELECT musculo FROM musculos_rutina WHERE rutina_id = %s', (rid,))]
    return jsonify(r)


# ─────────────────────────────────────────────────────────────
# USUARIOS (Admin)
# ─────────────────────────────────────────────────────────────

@app.route('/api/usuarios', methods=['GET'])
def get_usuarios():
    usuarios = query('SELECT id, nombre, email, rol, estado, created_at FROM usuarios')
    return jsonify(usuarios)


@app.route('/api/usuarios/<int:uid>', methods=['PUT'])
def actualizar_usuario(uid):
    data   = request.get_json()
    estado = data.get('estado')
    nombre = data.get('nombre')

    if estado:
        query('UPDATE usuarios SET estado = %s WHERE id = %s', (estado, uid), commit=True)
    if nombre:
        query('UPDATE usuarios SET nombre = %s WHERE id = %s', (nombre, uid), commit=True)

    return jsonify({'mensaje': 'Usuario actualizado'})


@app.route('/api/usuarios/<int:uid>', methods=['DELETE'])
def eliminar_usuario(uid):
    query('DELETE FROM usuarios WHERE id = %s', (uid,), commit=True)
    return jsonify({'mensaje': 'Usuario eliminado'})


# ─────────────────────────────────────────────────────────────
# SUSCRIPCIONES
# ─────────────────────────────────────────────────────────────

@app.route('/api/suscripciones', methods=['POST'])
def suscribir():
    data       = request.get_json()
    usuario_id = data.get('usuario_id')
    plan_id    = data.get('plan_id')

    if not usuario_id or not plan_id:
        return jsonify({'error': 'usuario_id y plan_id requeridos'}), 400

    nuevo_id = query(
        'INSERT INTO suscripciones (usuario_id, plan_id) VALUES (%s, %s)',
        (usuario_id, plan_id), commit=True
    )
    return jsonify({'mensaje': 'Suscripción exitosa', 'id': nuevo_id}), 201


@app.route('/api/suscripciones/<int:uid>', methods=['GET'])
def get_suscripciones(uid):
    subs = query(
        '''SELECT s.id, p.nombre as plan, p.precio, g.nombre as gimnasio, s.fecha
           FROM suscripciones s
           JOIN planes p ON s.plan_id = p.id
           JOIN gimnasios g ON p.gimnasio_id = g.id
           WHERE s.usuario_id = %s''',
        (uid,)
    )
    return jsonify(subs)


# ─────────────────────────────────────────────────────────────
# STATS (Admin dashboard)
# ─────────────────────────────────────────────────────────────

@app.route('/api/stats', methods=['GET'])
def get_stats():
    total_usuarios  = query('SELECT COUNT(*) as total FROM usuarios', one=True)['total']
    total_clientes  = query('SELECT COUNT(*) as total FROM usuarios WHERE rol = "cliente"', one=True)['total']
    total_gimnasios = query('SELECT COUNT(*) as total FROM gimnasios', one=True)['total']
    activos         = query('SELECT COUNT(*) as total FROM usuarios WHERE estado = "Activo"', one=True)['total']

    return jsonify({
        'total_usuarios':  total_usuarios,
        'total_clientes':  total_clientes,
        'total_gimnasios': total_gimnasios,
        'activos':         activos
    })


# ─────────────────────────────────────────────────────────────
if __name__ == '__main__':
    port = int(os.getenv('PORT', 5000))
    app.run(debug=False, host='0.0.0.0', port=port)

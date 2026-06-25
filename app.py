"""
Algoritmo de Cristian — Simulador de Sincronización de Relojes
==============================================================
Backend Flask completo. Guarda historial en PostgreSQL (Neon)
usando 2 tablas: sesiones_cristian + eventos_cristian.
Si DATABASE_URL no está configurada, funciona solo en memoria.
"""

import io
import os
import time
import uuid
from datetime import datetime

import psycopg2
from flask import Flask, jsonify, render_template, request, send_file, session
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "cambia-esta-clave-en-produccion")

DATABASE_URL = os.environ.get("DATABASE_URL")

# Historial en memoria por sesión (respaldo si no hay BD)
historial_memoria = {}


# ─────────────────────────────────────────────────────────
#  BASE DE DATOS
# ─────────────────────────────────────────────────────────

def get_db_connection():
    if not DATABASE_URL:
        return None
    try:
        url = DATABASE_URL.replace("&channel_binding=require", "").replace(
            "?channel_binding=require&", "?"
        )
        return psycopg2.connect(url)
    except Exception as e:
        print(f"[DB] Error de conexión: {e}")
        return None


def init_db():
    conn = get_db_connection()
    if not conn:
        print("[DB] Sin DATABASE_URL. Funcionando solo en memoria.")
        return
    try:
        cur = conn.cursor()

        # Tabla 1: Sesiones (cada vez que un visitante usa el simulador)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS sesiones_cristian (
                id         SERIAL PRIMARY KEY,
                session_id VARCHAR(64)  NOT NULL UNIQUE,
                creada_en  TIMESTAMP    NOT NULL DEFAULT NOW(),
                ip_origen  VARCHAR(45)  NULL
            )
        """)

        # Tabla 2: Eventos de sincronización por sesión
        cur.execute("""
            CREATE TABLE IF NOT EXISTS eventos_cristian (
                id           SERIAL PRIMARY KEY,
                session_id   VARCHAR(64) NOT NULL REFERENCES sesiones_cristian(session_id),
                fecha_hora   TIMESTAMP   NOT NULL DEFAULT NOW(),
                rtt_ms       INTEGER     NOT NULL,
                t_min_ms     INTEGER     NOT NULL,
                precision_ms FLOAT       NOT NULL,
                t_server     FLOAT       NOT NULL,
                t_new        FLOAT       NOT NULL,
                hora_servidor VARCHAR(20) NOT NULL,
                detalle      VARCHAR(255) NOT NULL
            )
        """)

        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_eventos_session
            ON eventos_cristian (session_id)
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_eventos_fecha
            ON eventos_cristian (fecha_hora)
        """)

        conn.commit()
        cur.close()
        conn.close()
        print("[DB] Tablas 'sesiones_cristian' y 'eventos_cristian' listas.")
    except Exception as e:
        print(f"[DB] Error al inicializar: {e}")


def get_or_create_session_db(session_id, ip):
    conn = get_db_connection()
    if not conn:
        return
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO sesiones_cristian (session_id, ip_origen)
            VALUES (%s, %s)
            ON CONFLICT (session_id) DO NOTHING
            """,
            (session_id, ip),
        )
        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print(f"[DB] Error al crear sesión: {e}")


def guardar_evento_db(session_id, rtt, t_min, precision, t_server, t_new, hora_servidor, detalle):
    conn = get_db_connection()
    if not conn:
        return
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO eventos_cristian
                (session_id, rtt_ms, t_min_ms, precision_ms, t_server, t_new, hora_servidor, detalle)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (session_id, rtt, t_min, precision, t_server, t_new, hora_servidor, detalle),
        )
        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print(f"[DB] Error al guardar evento: {e}")


def limpiar_eventos_db(session_id):
    conn = get_db_connection()
    if not conn:
        return
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM eventos_cristian WHERE session_id = %s", (session_id,))
        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print(f"[DB] Error al limpiar eventos: {e}")


def obtener_eventos_db(session_id):
    conn = get_db_connection()
    if not conn:
        return []
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT fecha_hora, rtt_ms, precision_ms, detalle
            FROM eventos_cristian
            WHERE session_id = %s
            ORDER BY fecha_hora DESC
            """,
            (session_id,),
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return rows
    except Exception as e:
        print(f"[DB] Error al obtener eventos: {e}")
        return []


# ─────────────────────────────────────────────────────────
#  HELPERS DE SESIÓN
# ─────────────────────────────────────────────────────────

def get_session_id():
    if "session_id" not in session:
        session["session_id"] = str(uuid.uuid4())
    return session["session_id"]


# ─────────────────────────────────────────────────────────
#  RUTAS
# ─────────────────────────────────────────────────────────

@app.route("/")
def home():
    sid = get_session_id()
    ip = request.remote_addr
    get_or_create_session_db(sid, ip)
    if sid not in historial_memoria:
        historial_memoria[sid] = []
    return render_template("index.html")


@app.route("/api/sincronizar", methods=["POST"])
def sincronizar():
    sid = get_session_id()
    data = request.json
    rtt    = int(data.get("rtt", 120))
    t_min  = int(data.get("t_min", 10))

    t_server   = time.time() * 1000
    t_new      = t_server + (rtt / 2.0)
    precision  = (rtt / 2.0) - t_min

    hora_servidor_str = datetime.fromtimestamp(t_server / 1000).strftime("%H:%M:%S.%f")[:-3]
    detalle = f"Sync OK. Servidor: {hora_servidor_str}. T_new=T_s+(RTT/2)."

    # Guardar en memoria
    evento = {
        "hora_accion":  datetime.now().strftime("%H:%M:%S"),
        "rtt":          f"{rtt} ms",
        "precision":    f"+/- {precision:.1f} ms",
        "detalle":      detalle,
    }
    if sid not in historial_memoria:
        historial_memoria[sid] = []
    historial_memoria[sid].append(evento)

    # Guardar en BD
    guardar_evento_db(sid, rtt, t_min, precision, t_server, t_new, hora_servidor_str, detalle)

    return jsonify({
        "success":   True,
        "t_server":  t_server,
        "t_new":     t_new,
        "precision": f"± {precision:.1f} ms",
        "db_conectado": get_db_connection() is not None,
    })


@app.route("/api/reiniciar", methods=["POST"])
def reiniciar():
    sid = get_session_id()
    historial_memoria[sid] = []
    limpiar_eventos_db(sid)
    return jsonify({"success": True})


@app.route("/api/estado")
def estado():
    conn = get_db_connection()
    db_ok = conn is not None
    if conn:
        conn.close()
    return jsonify({"db_conectado": db_ok})


@app.route("/api/reporte_pdf")
def generar_pdf():
    sid = get_session_id()

    # Intentar obtener de BD, si no usar memoria
    eventos_bd = obtener_eventos_db(sid)
    usar_bd = len(eventos_bd) > 0
    eventos_mem = historial_memoria.get(sid, [])

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter,
                            leftMargin=40, rightMargin=40,
                            topMargin=50, bottomMargin=40)
    styles = getSampleStyleSheet()
    story = []

    # Título
    story.append(Paragraph("Reporte Científico — Algoritmo de Cristian", styles["Title"]))
    story.append(Paragraph("Sincronización de Relojes Distribuidos", styles["Heading2"]))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        f"Generado: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | "
        f"Sesión: {sid[:16]}... | Fuente: {'Base de Datos (Neon)' if usar_bd else 'Memoria'}",
        styles["Normal"]
    ))
    story.append(Spacer(1, 16))

    # Fórmula
    story.append(Paragraph("Fórmula Aplicada", styles["Heading2"]))
    story.append(Paragraph(
        "T_new = T_server + (RTT / 2)   |   Precision = (RTT / 2) - T_min",
        styles["Normal"]
    ))
    story.append(Spacer(1, 14))

    # Tabla
    story.append(Paragraph("Historial de Sincronizaciones", styles["Heading2"]))

    if usar_bd:
        data = [["Hora", "RTT (ms)", "Precisión (ms)", "Detalle"]]
        for row in eventos_bd:
            data.append([
                row[0].strftime("%H:%M:%S"),
                str(row[1]),
                f"± {row[2]:.1f}",
                row[3],
            ])
    elif eventos_mem:
        data = [["Hora", "RTT", "Precisión", "Detalle"]]
        for ev in reversed(eventos_mem):
            data.append([ev["hora_accion"], ev["rtt"], ev["precision"], ev["detalle"]])
    else:
        data = None

    if data:
        tabla = Table(data, colWidths=[55, 60, 75, 310], hAlign="LEFT")
        tabla.setStyle(TableStyle([
            ("BACKGROUND",  (0, 0), (-1, 0),  colors.HexColor("#0b1329")),
            ("TEXTCOLOR",   (0, 0), (-1, 0),  colors.HexColor("#00f2fe")),
            ("FONTNAME",    (0, 0), (-1, 0),  "Helvetica-Bold"),
            ("FONTSIZE",    (0, 0), (-1, -1), 8),
            ("GRID",        (0, 0), (-1, -1), 0.4, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("VALIGN",      (0, 0), (-1, -1), "MIDDLE"),
        ]))
        story.append(tabla)
    else:
        story.append(Paragraph("No hay sincronizaciones registradas en esta sesión.", styles["Normal"]))

    doc.build(story)
    buffer.seek(0)

    nombre = f"Reporte_Cristian_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    return send_file(buffer, as_attachment=True, download_name=nombre, mimetype="application/pdf")


init_db()

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))

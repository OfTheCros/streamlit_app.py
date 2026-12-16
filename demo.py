"""Datos de ejemplo (ficticios) con el mismo formato que devuelve Supabase. Solo para probar el panel."""
from __future__ import annotations

import random
import uuid
from datetime import datetime, timedelta, timezone

from cmb_data import GRADOS

NOMBRES = ["Ana", "Luis", "María", "José", "Carlos", "Sofía", "Diego", "Lucía", "Pedro", "Valeria", "Andrés", "Camila", "Mateo", "Daniela", "Jorge"]
APELLIDOS = ["López", "García", "Pérez", "Hernández", "Morales", "Ramírez", "Castillo", "Méndez", "Ortiz", "Cruz", "Reyes", "Tzoc", "Xiloj"]
MATERIAS = ["Matemática", "Comunicación", "Ciencias", "Sociales"]
UAS = ["Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36",
       "Mozilla/5.0 (Linux; Android 13; SM-A135M) AppleWebKit/537.36 Chrome/126.0 Mobile Safari/537.36",
       "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 Version/17.5 Mobile Safari/604.1",
       "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:127.0) Gecko/20100101 Firefox/127.0"]


class DemoAPI:
    demo = True
    email = "demo@cmb.local"

    def logout(self):
        pass

    def asegurar(self):
        pass

    def rpc(self, fn, args=None, **kw):
        return generar(2026, 60)["sesiones"] if fn == "panel_sesiones" else []


def _iso(d: datetime) -> str:
    return d.astimezone(timezone.utc).isoformat()


def generar(ciclo: int, dias: int, semilla: int = 7) -> dict:
    rnd = random.Random(semilla)
    ahora = datetime.now(timezone.utc)
    cuota = 200
    al, ma, co, cu = [], [], [], []

    def cuenta(rol, ref, email, creado):
        ult = None if rnd.random() < 0.1 else ahora - timedelta(hours=rnd.expovariate(1 / 60))
        cu.append(dict(user_id=str(uuid.UUID(int=rnd.getrandbits(128))), email=email, rol=rol, ref_id=ref,
                       creado=_iso(creado), ultimo_acceso=_iso(ult) if ult else None, confirmado=True))

    cu.append(dict(user_id=str(uuid.UUID(int=rnd.getrandbits(128))), email="admin@cmb.local", rol="admin", ref_id=None,
                   creado=_iso(ahora - timedelta(days=300)), ultimo_acceso=_iso(ahora - timedelta(minutes=3)), confirmado=True))
    for i in range(1, 141):
        e = rnd.choices(["Activo", "Suspendido", "Baja"], [90, 6, 4])[0]
        cod = f"CMB{26}{i:03d}"
        al.append(dict(id=i, codigo=cod, nombres=rnd.choice(NOMBRES), apellidos=f"{rnd.choice(APELLIDOS)} {rnd.choice(APELLIDOS)}",
                       grado=GRADOS[i % 6], ciclo_escolar=str(ciclo), estado=e, creado=_iso(ahora - timedelta(days=rnd.randint(30, 300)))))
        if i not in (7, 33):   # dos alumnos sin cuenta, para mostrar la alerta
            cuenta("alumno", i, f"a.{cod.lower()}@cmb.local", ahora - timedelta(days=rnd.randint(20, 250)))
    secciones = ["inscripcion", "panelControl", "mensualidades", "pagosExtras", "gestionMaestros", "boleta", "consolidado"]
    for i in range(1, 13):
        ma.append(dict(id=i, usuario=f"docente{i}", nombre=rnd.choice(NOMBRES), apellidos=rnd.choice(APELLIDOS),
                       asesoria_grado=GRADOS[i % 6] if i <= 6 else "", ver_todas_boletas=i == 1,
                       permisos={"secciones": {s: True for s in rnd.sample(secciones, rnd.randint(0, 3))}}, creado=_iso(ahora - timedelta(days=200))))
        cuenta("maestro", i, f"m.docente{i}@cmb.local", ahora - timedelta(days=200))
    for i in range(1, 4):
        co.append(dict(id=i, usuario=f"caja{i}", nombre=rnd.choice(NOMBRES), apellidos=rnd.choice(APELLIDOS), creado=_iso(ahora - timedelta(days=150))))
        cuenta("contable", i, f"c.caja{i}@cmb.local", ahora - timedelta(days=150))
    asg = [dict(maestro_id=m["id"], grado=g, materia=mat) for m in ma for g in rnd.sample(GRADOS, 2) for mat in rnd.sample(MATERIAS, 2)]

    # historial de accesos (horas locales = UTC-6), más movimiento entre semana y a media mañana
    hi = []
    for d in range(dias, -1, -1):
        dia = ahora - timedelta(days=d)
        if dia.weekday() >= 5 and rnd.random() < 0.7:
            continue
        for c in cu:
            if rnd.random() < (0.55 if c["rol"] == "alumno" else 0.8):
                h = int(min(23, max(0, rnd.gauss(9.5 if c["rol"] != "alumno" else 14, 3)))) + 6
                f = dia.replace(hour=0, minute=rnd.randint(0, 59), second=rnd.randint(0, 59)) + timedelta(hours=h)
                if f <= ahora:
                    hi.append(dict(fecha=_iso(f), accion="login", actor_id=c["user_id"], actor_usuario=c["email"], ip=f"190.{rnd.randint(1, 250)}.{rnd.randint(1, 250)}.{rnd.randint(1, 250)}"))
                    if rnd.random() < 0.6:
                        hi.append(dict(fecha=_iso(f + timedelta(minutes=rnd.randint(5, 90))), accion="logout", actor_id=c["user_id"], actor_usuario=c["email"], ip=None))

    ses = []
    for c in rnd.sample(cu, 9):
        ref = ahora - timedelta(minutes=rnd.choice([1, 4, 9, 18, 33, 50, 62, 140, 400]))
        ses.append(dict(session_id=str(uuid.uuid4()), user_id=c["user_id"], email=c["email"], rol=c["rol"], ref_id=c["ref_id"],
                        creada=_iso(ref - timedelta(minutes=rnd.randint(5, 120))), refrescada=_iso(ref), user_agent=rnd.choice(UAS), ip=f"190.{rnd.randint(1, 250)}.1.{rnd.randint(1, 250)}"))

    activos = [a for a in al if a["estado"] == "Activo"]
    pg, ex, no, au = [], [], [], []
    cuentas_rol = {r: [c for c in cu if c["rol"] == r] for r in ("maestro", "contable", "admin")}
    n_recibo = 1
    for a in activos:
        for m in range(0, 10):
            if rnd.random() < max(0.25, 0.95 - m * 0.07):
                f = ahora - timedelta(days=rnd.randint(1, 300))
                fa = ahora - timedelta(days=rnd.randint(0, dias), hours=rnd.randint(0, 8))
                pg.append(dict(alumno_id=a["id"], mes_index=m, fecha=_iso(f), monto=cuota, recibo=f"{n_recibo:08d}", cobrado_por="caja"))
                n_recibo += 1
                if rnd.random() < 0.15:
                    au.append(dict(id=len(au) + 1, fecha=_iso(fa), usuario=rnd.choice(cuentas_rol["contable"])["user_id"], rol="contable", tabla="pagos_mensualidad",
                                   operacion="INSERT", fila_anterior=None, fila_nueva=pg[-1]))
        if rnd.random() < 0.4:
            ex.append(dict(alumno_id=a["id"], concepto=rnd.choice(["Graduación", "Excursión", "Uniforme"]), monto=rnd.choice([50, 75, 100, 150]),
                           fecha=_iso(ahora - timedelta(days=rnd.randint(1, 120))), recibo=f"E{a['id']:05d}"))
        for b in (1, 2, 3):
            for mat in MATERIAS:
                v = max(0, min(100, round(rnd.gauss(72 - 3 * (b == 3), 14))))
                no.append(dict(alumno_id=a["id"], bimestre=b, materia=mat, valor=v))
                if rnd.random() < 0.05:
                    au.append(dict(id=len(au) + 1, fecha=_iso(ahora - timedelta(days=rnd.randint(0, dias), hours=rnd.randint(0, 8))),
                                   usuario=rnd.choice(cuentas_rol["maestro"])["user_id"], rol="maestro", tabla="notas", operacion="UPDATE",
                                   fila_anterior={"valor": max(0, v - 5), "alumno_id": a["id"], "materia": mat, "bimestre": b}, fila_nueva=no[-1]))
    au.append(dict(id=len(au) + 1, fecha=_iso(ahora - timedelta(days=2)), usuario=cuentas_rol["admin"][0]["user_id"], rol="admin", tabla="alumnos",
                   operacion="UPDATE", fila_anterior={"nombres": "Ana", "apellidos": "López", "estado": "Activo"}, fila_nueva={"nombres": "Ana", "apellidos": "López", "estado": "Suspendido"}))
    au.sort(key=lambda r: r["fecha"], reverse=True)

    ta, en = [], []
    for i in range(1, 41):
        m = rnd.choice(ma)
        ta.append(dict(id=i, titulo=f"Tarea {i}", materia=rnd.choice(MATERIAS), grado=rnd.choice(GRADOS), bimestre=rnd.randint(1, 3), creado_por=str(m["id"]),
                       fecha_creacion=_iso(ahora - timedelta(days=rnd.randint(1, 120))), fecha_entrega=None))
        for a in rnd.sample(activos, 25):
            en.append(dict(id=len(en) + 1, tarea_id=i, alumno_id=a["id"], calificacion=None if rnd.random() < 0.3 else round(rnd.uniform(5, 10), 1),
                           fecha_entrega=_iso(ahora - timedelta(days=rnd.randint(0, 100))), fecha_calificacion=None))
    an = [dict(id=i, titulo=f"Aviso {i}", autor_id=str(rnd.choice(ma)["id"]), autor_nombre="Docente", autor_rol="maestro", grados=["Todos"],
               fecha_creacion=_iso(ahora - timedelta(days=rnd.randint(1, 90)))) for i in range(1, 9)]
    le = [dict(anuncio_id=a["id"], usuario_id=str(c["ref_id"]), rol="alumno", fecha=_iso(ahora)) for a in an for c in rnd.sample([c for c in cu if c["rol"] == "alumno"], 60)]

    return dict(cfg=[{"clave": "cuota_mensual", "valor": cuota}, {"clave": "colegio_ciclo_activo", "valor": str(ciclo)}],
                cuentas=cu, sesiones=ses, historial=hi, alumnos=al, maestros=ma, contables=co, asignaciones=asg, pagos=pg, extras=ex,
                notas=no, tareas=ta, entregas=en, anuncios=an, lecturas=le, auditoria=au)

"""Carga de datos desde Supabase y preparación (DataFrames) para el panel."""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

TZ = "America/Guatemala"
ROLES = {"alumno": "Estudiante", "maestro": "Docente", "contable": "Personal administrativo", "admin": "Administración"}
MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct"]
GRADOS = ["Primero", "Segundo", "Tercero", "Cuarto Bachillerato", "Quinto Bachillerato", "Bachillerato por Madurez"]
OPERACION = {"INSERT": "Alta", "UPDATE": "Cambio", "DELETE": "Eliminación"}
TABLAS = {"pagos_mensualidad": "Mensualidades", "extras_historial": "Pagos extras", "extras_pagados": "Extras (acumulado)",
          "notas": "Notas", "examenes_bimestrales": "Exámenes", "actitudinal_notas": "Actitudinal", "alumnos": "Alumnos"}


def _ahora() -> pd.Timestamp:
    return pd.Timestamp.now(tz=TZ)


def _fecha(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, utc=True, errors="coerce", format="mixed").dt.tz_convert(TZ)


def _df(rows, cols) -> pd.DataFrame:
    d = pd.DataFrame(rows or [])
    for c in cols:
        if c not in d.columns:
            d[c] = None
    return d[cols].copy()


# ------------------------------------------------------------------ descarga
def descargar(api, ciclo: str, dias: int) -> tuple[dict, dict]:
    """Devuelve (datos_crudos, avisos). Cada consulta falla por separado sin tumbar el panel."""
    desde = (pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=dias)).isoformat()
    cic = {"ciclo_escolar": f"eq.{ciclo}"}
    sel = api.select
    jobs = {
        "cfg": lambda: sel("config", "clave,valor"),
        "cuentas": lambda: api.rpc("panel_cuentas"),
        "sesiones": lambda: api.rpc("panel_sesiones"),
        "historial": lambda: api.rpc("panel_historial", {"p_dias": dias, "p_limite": 30000}, limite=30000),
        # Nunca se piden las columnas foto / archivo_data (base64 pesado) ni datos médicos
        "alumnos": lambda: sel("alumnos", "id,codigo,nombres,apellidos,grado,ciclo_escolar,estado,creado", orden="id"),
        "maestros": lambda: sel("maestros", "id,usuario,nombre,apellidos,asesoria_grado,ver_todas_boletas,permisos,creado", orden="id"),
        "contables": lambda: sel("contables", "id,usuario,nombre,apellidos,creado", orden="id"),
        "asignaciones": lambda: sel("maestro_asignaciones", "maestro_id,grado,materia"),
        "pagos": lambda: sel("pagos_mensualidad", "alumno_id,mes_index,fecha,monto,recibo,cobrado_por", cic),
        "extras": lambda: sel("extras_historial", "alumno_id,concepto,monto,fecha,recibo", cic),
        "notas": lambda: sel("notas", "alumno_id,bimestre,materia,valor", cic),
        "tareas": lambda: sel("tareas", "id,titulo,materia,grado,bimestre,creado_por,fecha_creacion,fecha_entrega", cic),
        "entregas": lambda: sel("entregas", "id,tarea_id,alumno_id,calificacion,fecha_entrega,fecha_calificacion"),
        "anuncios": lambda: sel("anuncios", "id,titulo,autor_id,autor_nombre,autor_rol,grados,fecha_creacion"),
        "lecturas": lambda: sel("anuncio_lecturas", "anuncio_id,usuario_id,rol,fecha"),
        "auditoria": lambda: sel("auditoria", "id,fecha,usuario,rol,tabla,operacion,fila_anterior,fila_nueva",
                                 {"fecha": f"gte.{desde}"}, orden="fecha.desc", limite=20000),
    }
    api.asegurar()
    raw, avisos = {}, {}

    def correr(k):
        try:
            return k, jobs[k](), None
        except Exception as e:  # noqa: BLE001
            return k, [], str(e)

    with ThreadPoolExecutor(max_workers=6) as ex:
        for k, rows, err in ex.map(correr, jobs):
            raw[k] = rows
            if err:
                avisos[k] = err
    return raw, avisos


# ------------------------------------------------------------------ utilidades
def parse_ua(ua: str | None) -> str:
    if not ua:
        return "—"
    so = next((n for p, n in [("Windows", "Windows"), ("Android", "Android"), ("iPhone|iPad|iOS", "iOS"),
                              ("Mac OS", "macOS"), ("Linux", "Linux")] if re.search(p, ua)), "Otro")
    nav = next((n for p, n in [("Edg/", "Edge"), ("OPR/|Opera", "Opera"), ("Firefox", "Firefox"), ("Chrome|CriOS", "Chrome"),
                              ("Safari", "Safari")] if re.search(p, ua)), "Navegador")
    return f"{nav} · {so}"


def hace(minutos: float | None) -> str:
    if minutos is None or pd.isna(minutos):
        return "—"
    m = int(minutos)
    if m < 1:
        return "ahora"
    if m < 60:
        return f"hace {m} min"
    if m < 1440:
        return f"hace {m // 60} h"
    return f"hace {m // 1440} d"


def _rol_de_usuario(u: str | None) -> str | None:
    u = (u or "").lower()
    return {"a.": "alumno", "m.": "maestro", "c.": "contable"}.get(u[:2]) or ("admin" if u.startswith("admin@") else None)


def _detalle(tabla: str, ant: dict | None, nue: dict | None) -> str:
    f = nue or ant or {}
    al = f.get("alumno_id")
    try:
        if tabla == "pagos_mensualidad":
            return f"{MESES[int(f.get('mes_index', 0))]} · alumno {al} · recibo {f.get('recibo') or '—'} · Q{f.get('monto') if f.get('monto') is not None else '(cuota)'}"
        if tabla == "extras_historial":
            return f"{f.get('concepto')} · alumno {al} · recibo {f.get('recibo')} · Q{f.get('monto')}"
        if tabla == "extras_pagados":
            return f"{f.get('concepto')} · alumno {al} · acumulado Q{f.get('monto')}"
        if tabla == "notas":
            a = f"{ant['valor']} → " if ant and nue and 'valor' in ant else ""
            return f"alumno {al} · {f.get('materia')} · B{f.get('bimestre')}: {a}{f.get('valor')}"
        if tabla == "examenes_bimestrales":
            a = f"{ant['nota']} → " if ant and nue and 'nota' in ant else ""
            return f"alumno {al} · {f.get('materia')} · B{f.get('bimestre')}: {a}{f.get('nota')}"
        if tabla == "actitudinal_notas":
            return f"alumno {al} · {f.get('materia')} · {f.get('aspecto')}: {f.get('valor')}"
        if tabla == "alumnos":
            s = f"{f.get('nombres')} {f.get('apellidos')}"
            if ant and nue:
                for c in ("estado", "grado", "ciclo_escolar"):
                    if ant.get(c) != nue.get(c):
                        s += f" · {c}: {ant.get(c)} → {nue.get(c)}"
            return s
    except Exception:  # noqa: BLE001
        pass
    return str(f)[:120]


def armar_sesiones(rows, uid_info: dict, ventana_min: int = 75) -> pd.DataFrame:
    cols = ["session_id", "user_id", "email", "rol", "ref_id", "creada", "refrescada", "user_agent", "ip"]
    d = _df(rows, cols)
    for c in ("creada", "refrescada"):
        d[c] = _fecha(d[c])
    d["nombre"] = d["user_id"].map(lambda u: uid_info.get(u, ("", ""))[0]).replace("", pd.NA).fillna(d["email"])
    d["rol_txt"] = d["rol"].map(ROLES).fillna("Sin perfil")
    d["min_inactivo"] = (_ahora() - d["refrescada"]).dt.total_seconds() / 60
    d["ultima_actividad"] = d["min_inactivo"].map(hace)
    d["dispositivo"] = d["user_agent"].map(parse_ua)
    d["en_linea"] = d["min_inactivo"] <= ventana_min
    return d.sort_values("refrescada", ascending=False).reset_index(drop=True)


# ------------------------------------------------------------------ preparación
def preparar(raw: dict, ciclo: str, dias: int) -> dict:
    cfg = {r["clave"]: r["valor"] for r in raw.get("cfg", [])}
    try:
        cuota = float(cfg.get("cuota_mensual") or 200)
    except (TypeError, ValueError):
        cuota = 200.0

    al = _df(raw.get("alumnos"), ["id", "codigo", "nombres", "apellidos", "grado", "ciclo_escolar", "estado", "creado"])
    al["nombre"] = (al["nombres"].fillna("") + " " + al["apellidos"].fillna("")).str.strip()
    al["ciclo_escolar"] = al["ciclo_escolar"].astype(str)

    ma = _df(raw.get("maestros"), ["id", "usuario", "nombre", "apellidos", "asesoria_grado", "ver_todas_boletas", "permisos", "creado"])
    ma["nombre_completo"] = (ma["nombre"].fillna("") + " " + ma["apellidos"].fillna("")).str.strip()
    ma["secciones"] = ma["permisos"].map(lambda p: ", ".join(sorted(k for k, v in ((p or {}).get("secciones") or {}).items() if v)) if isinstance(p, dict) else "")
    asg = _df(raw.get("asignaciones"), ["maestro_id", "grado", "materia"])
    ma["n_asignaciones"] = ma["id"].map(asg.groupby("maestro_id").size()).fillna(0).astype(int)
    ma["grados_asignados"] = ma["id"].map(asg.groupby("maestro_id")["grado"].agg(lambda s: ", ".join(sorted(set(s))))).fillna("")

    co = _df(raw.get("contables"), ["id", "usuario", "nombre", "apellidos", "creado"])
    co["nombre_completo"] = (co["nombre"].fillna("") + " " + co["apellidos"].fillna("")).str.strip()

    # --- cuentas -> personas
    cu = _df(raw.get("cuentas"), ["user_id", "email", "rol", "ref_id", "creado", "ultimo_acceso", "confirmado"])
    cu["creado"], cu["ultimo_acceso"] = _fecha(cu["creado"]), _fecha(cu["ultimo_acceso"])
    cu["ref_id"] = pd.to_numeric(cu["ref_id"], errors="coerce")
    mapa = {
        "alumno": al.set_index("id")[["nombre", "codigo"]].rename(columns={"codigo": "ident"}),
        "maestro": ma.set_index("id")[["nombre_completo", "usuario"]].rename(columns={"nombre_completo": "nombre", "usuario": "ident"}),
        "contable": co.set_index("id")[["nombre_completo", "usuario"]].rename(columns={"nombre_completo": "nombre", "usuario": "ident"}),
    }

    def quien(r):
        if r["rol"] == "admin":
            return pd.Series({"nombre": "Administrador", "ident": "admin"})
        m = mapa.get(r["rol"])
        if m is not None and pd.notna(r["ref_id"]) and int(r["ref_id"]) in m.index:
            x = m.loc[int(r["ref_id"])]
            return pd.Series({"nombre": x["nombre"], "ident": x["ident"]})
        return pd.Series({"nombre": r["email"], "ident": r["email"]})

    cu[["nombre", "ident"]] = cu.apply(quien, axis=1) if len(cu) else pd.DataFrame(columns=["nombre", "ident"])
    cu["rol_txt"] = cu["rol"].map(ROLES).fillna("Sin perfil")
    uid_info = {r.user_id: (r.nombre, r.rol) for r in cu.itertuples()}

    # --- historial
    hi = _df(raw.get("historial"), ["fecha", "accion", "actor_id", "actor_usuario", "ip"])
    hi["fecha"] = _fecha(hi["fecha"])
    hi["rol"] = hi["actor_id"].map(lambda u: uid_info.get(u, (None, None))[1])
    hi["rol"] = hi["rol"].fillna(hi["actor_usuario"].map(_rol_de_usuario))
    hi["rol_txt"] = hi["rol"].map(ROLES).fillna("Desconocido")
    hi["nombre"] = hi["actor_id"].map(lambda u: uid_info.get(u, (None, None))[0]).fillna(hi["actor_usuario"])
    logins = hi[hi["accion"] == "login"].copy()

    # --- auditoría (actividad)
    au = _df(raw.get("auditoria"), ["id", "fecha", "usuario", "rol", "tabla", "operacion", "fila_anterior", "fila_nueva"])
    au["fecha"] = _fecha(au["fecha"])
    au["quien"] = au["usuario"].map(lambda u: uid_info.get(u, (None, None))[0]).fillna("(sistema)")
    au["rol_txt"] = au["rol"].map(ROLES).fillna(au["rol"].fillna("—"))
    au["modulo"] = au["tabla"].map(TABLAS).fillna(au["tabla"])
    au["accion"] = au["operacion"].map(OPERACION).fillna(au["operacion"])
    au["detalle"] = [_detalle(t, a, n) for t, a, n in zip(au["tabla"], au["fila_anterior"], au["fila_nueva"])]

    # --- pagos
    pg = _df(raw.get("pagos"), ["alumno_id", "mes_index", "fecha", "monto", "recibo", "cobrado_por"])
    pg["fecha"] = _fecha(pg["fecha"])
    pg["monto"] = pd.to_numeric(pg["monto"], errors="coerce").fillna(cuota)
    pg["mes"] = pg["mes_index"].map(lambda i: MESES[int(i)] if pd.notna(i) and 0 <= int(i) < 10 else "?")
    ex = _df(raw.get("extras"), ["alumno_id", "concepto", "monto", "fecha", "recibo"])
    ex["fecha"], ex["monto"] = _fecha(ex["fecha"]), pd.to_numeric(ex["monto"], errors="coerce").fillna(0)

    # --- académico
    no = _df(raw.get("notas"), ["alumno_id", "bimestre", "materia", "valor"])
    no["valor"] = pd.to_numeric(no["valor"], errors="coerce")
    no = no.merge(al[["id", "grado"]].rename(columns={"id": "alumno_id"}), on="alumno_id", how="left")
    ta = _df(raw.get("tareas"), ["id", "titulo", "materia", "grado", "bimestre", "creado_por", "fecha_creacion", "fecha_entrega"])
    ta["fecha_creacion"] = _fecha(ta["fecha_creacion"])
    en = _df(raw.get("entregas"), ["id", "tarea_id", "alumno_id", "calificacion", "fecha_entrega", "fecha_calificacion"])
    en = en[en["tarea_id"].isin(ta["id"])].copy()
    en["fecha_entrega"] = _fecha(en["fecha_entrega"])
    an = _df(raw.get("anuncios"), ["id", "titulo", "autor_id", "autor_nombre", "autor_rol", "grados", "fecha_creacion"])
    an["fecha_creacion"] = _fecha(an["fecha_creacion"])
    le = _df(raw.get("lecturas"), ["anuncio_id", "usuario_id", "rol", "fecha"])

    return dict(cfg=cfg, cuota=cuota, ciclo=ciclo, dias=dias, alumnos=al, maestros=ma, contables=co, cuentas=cu,
                uid_info=uid_info, historial=hi, logins=logins, auditoria=au, pagos=pg, extras=ex, notas=no,
                tareas=ta, entregas=en, anuncios=an, lecturas=le, sesiones_raw=raw.get("sesiones", []),
                cargado=_ahora())

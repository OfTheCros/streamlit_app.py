"""Panel de monitoreo — Colegio Mixto Belén (página aparte, conectada a Supabase).
Ejecutar:  streamlit run app.py
"""
from __future__ import annotations

import os

import altair as alt
import pandas as pd
import streamlit as st

import cmb_data as D
from cmb_api import ApiError, SupabaseAPI
from demo import DemoAPI, generar

st.set_page_config(page_title="Panel CMB · Monitoreo", page_icon="📊", layout="wide")
st.markdown("""<style>
.block-container{padding-top:2.2rem;max-width:1400px}
h1{font-size:1.7rem!important;margin-bottom:.2rem}
.sub{color:#5b6572;margin:-.3rem 0 1rem}
[data-testid="stMetricValue"]{font-size:1.7rem}
</style>""", unsafe_allow_html=True)

# ---------------------------------------------------------------- configuración
URL_DEF = "https://lngqjmpgqpwqjfdsigvp.supabase.co"                 # proyecto del sistema escolar
KEY_DEF = "sb_publishable_X62IYr08ZF7FBsRIqEucKQ_jSS3l36R"           # clave pública (la misma que ya está en db.js)


def cfg(nombre: str, defecto: str) -> str:
    if os.environ.get(nombre):
        return os.environ[nombre]
    try:
        return str(st.secrets[nombre])
    except Exception:  # noqa: BLE001
        return defecto


# ---------------------------------------------------------------- gráficos (paleta validada, orden fijo)
AZUL, NARANJA, AQUA, AMARILLO = "#257de0", "#f47230", "#00b894", "#f2a600"
ROL_ESC = alt.Scale(domain=[D.ROLES[r] for r in ("alumno", "maestro", "contable", "admin")], range=[AZUL, NARANJA, AQUA, AMARILLO])
DIAS_ES = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


def _estilo(c: alt.Chart, alto: int = 260) -> alt.Chart:
    return (c.properties(height=alto)
            .configure_view(stroke=None)
            .configure_axis(grid=True, gridColor="#e8ebf0", domain=False, tickColor="#e8ebf0", labelColor="#5b6572", titleColor="#5b6572", labelFontSize=11)
            .configure_legend(orient="top", title=None, columns=3, labelColor="#1b2430", symbolType="square")
            .configure_title(anchor="start", color="#1b2430", fontSize=13, fontWeight=600))


def mostrar(c: alt.Chart, alto: int = 260):
    try:
        st.altair_chart(_estilo(c, alto), width="stretch")
    except TypeError:
        st.altair_chart(_estilo(c, alto), use_container_width=True)


def tabla(df: pd.DataFrame, **kw):
    try:
        st.dataframe(df, width="stretch", hide_index=True, **kw)
    except TypeError:
        st.dataframe(df, use_container_width=True, hide_index=True, **kw)


def descargar(df: pd.DataFrame, nombre: str, key: str):
    st.download_button("⬇ Descargar CSV", df.to_csv(index=False).encode("utf-8-sig"), f"{nombre}.csv", "text/csv", key=key)


def sin_tz(s: pd.Series) -> pd.Series:
    return s.dt.tz_localize(None)


def barras_dia(df: pd.DataFrame, col_fecha: str, serie: str | None, titulo: str, dias: int, escala=ROL_ESC):
    """Barras por día (apiladas por `serie`), con los días sin datos en cero."""
    if df.empty:
        st.caption("Sin datos en el periodo.")
        return
    d = df.copy()
    d["dia"] = sin_tz(d[col_fecha]).dt.normalize()
    g = d.groupby(["dia"] + ([serie] if serie else [])).size().reset_index(name="n")
    enc = [alt.Tooltip("dia:T", title="Día", format="%d %b %Y"), alt.Tooltip("n:Q", title="Eventos")]
    x = alt.X("dia:T", title=None, axis=alt.Axis(format="%d %b", labelOverlap=True))
    if serie:
        c = alt.Chart(g, title=titulo).mark_bar(stroke="white", strokeWidth=1, cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
            x=x, y=alt.Y("n:Q", title=None), color=alt.Color(f"{serie}:N", scale=escala), tooltip=enc + [alt.Tooltip(f"{serie}:N", title="Rol")])
    else:
        c = alt.Chart(g, title=titulo).mark_bar(color=AZUL, cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(x=x, y=alt.Y("n:Q", title=None), tooltip=enc)
    mostrar(c)


def barras(df: pd.DataFrame, x: str, y: str, titulo: str, color: str | None = None, escala=None, horizontal=False, orden=None,
           alto=260, fmt=None, apilado=True):
    if df.empty:
        st.caption("Sin datos.")
        return
    tip = [alt.Tooltip(f"{x}:N", title=x), alt.Tooltip(f"{y}:Q", title=y, format=fmt or ",.0f")] + ([alt.Tooltip(f"{color}:N", title=color)] if color else [])
    largo = df[x].astype(str).str.len().max() > 8 and len(df[x].unique()) > 3
    ex = alt.X(f"{x}:N", title=None, sort=orden, axis=alt.Axis(labelAngle=-30 if largo else 0, labelOverlap=False, labelLimit=160))
    ey = alt.Y(f"{y}:Q", title=None)
    kw = dict(cornerRadiusTopLeft=3, cornerRadiusTopRight=3) if not horizontal else dict(cornerRadiusTopRight=3, cornerRadiusBottomRight=3)
    if color:
        col = alt.Color(f"{color}:N", scale=escala) if escala else alt.Color(f"{color}:N", scale=alt.Scale(range=[AZUL, NARANJA, AQUA, AMARILLO]))
        m = alt.Chart(df, title=titulo).mark_bar(stroke="white", strokeWidth=1, **kw)
        enc = dict(color=col, tooltip=tip)
        if not apilado:
            enc["xOffset" if not horizontal else "yOffset"] = alt.XOffset(f"{color}:N") if not horizontal else alt.YOffset(f"{color}:N")
    else:
        m = alt.Chart(df, title=titulo).mark_bar(color=AZUL, **kw)
        enc = dict(tooltip=tip)
    c = m.encode(x=ex, y=ey, **enc) if not horizontal else m.encode(y=alt.Y(f"{x}:N", title=None, sort=orden, axis=alt.Axis(labelOverlap=False, labelLimit=200)), x=alt.X(f"{y}:Q", title=None), **enc)
    mostrar(c, max(alto, 26 * len(df) + 60) if horizontal else alto)


# ---------------------------------------------------------------- carga con caché
@st.cache_data(ttl=180, show_spinner=False)
def cargar(_api, uid: str, ciclo: str, dias: int, version: int):
    if getattr(_api, "demo", False):
        raw, avisos = generar(int(ciclo), dias), {}
    else:
        raw, avisos = D.descargar(_api, ciclo, dias)
    return D.preparar(raw, ciclo, dias), avisos


@st.cache_data(ttl=600, show_spinner=False)
def ciclo_activo(_api, uid: str) -> str:
    """Ciclo escolar activo configurado en el sistema (config.colegio_ciclo_activo)."""
    if getattr(_api, "demo", False):
        return str(pd.Timestamp.now().year)
    try:
        r = _api.select("config", "clave,valor", {"clave": "eq.colegio_ciclo_activo"})
        return str(r[0]["valor"]).strip('"') if r else ""
    except Exception:  # noqa: BLE001
        return ""


# ---------------------------------------------------------------- inicio de sesión
def vista_login():
    st.title("📊 Panel de monitoreo · Colegio Mixto Belén")
    st.markdown('<p class="sub">Acceso solo para el administrador del sistema escolar.</p>', unsafe_allow_html=True)
    c, _ = st.columns([1, 1.4])
    with c:
        with st.form("login"):
            u = st.text_input("Usuario", value="admin")
            p = st.text_input("Contraseña", type="password")
            ok = st.form_submit_button("Ingresar", type="primary")
        if ok:
            api = SupabaseAPI(cfg("SUPABASE_URL", URL_DEF), cfg("SUPABASE_ANON_KEY", KEY_DEF))
            try:
                with st.spinner("Verificando..."):
                    api.login(u, p)
                st.session_state.update(api=api, version=0)
                st.rerun()
            except (ApiError, Exception) as e:  # noqa: BLE001
                st.error(str(e))
        if st.button("Ver demostración con datos ficticios"):
            st.session_state.update(api=DemoAPI(), version=0)
            st.rerun()
        st.caption("Se usa la misma cuenta administradora del sistema. El panel solo lee datos; no modifica nada.")


# ---------------------------------------------------------------- vistas
def kpi(col, titulo, valor, ayuda=None):
    col.metric(titulo, valor, help=ayuda, border=True)


def vista_resumen(ds, ses, ventana):
    cu, al, lg = ds["cuentas"], ds["alumnos"], ds["logins"]
    hoy = D._ahora().normalize()
    act = al[(al["ciclo_escolar"] == ds["ciclo"]) & (al["estado"] == "Activo")]
    if act.empty and len(al):
        por_ciclo = al.groupby("ciclo_escolar").size().to_dict()
        st.info(f"No hay estudiantes activos en el ciclo {ds['ciclo']}. En la base hay: "
                + ", ".join(f"ciclo {k}: {v}" for k, v in sorted(por_ciclo.items())) + ". Cambia el **Ciclo escolar** en la barra lateral.")
    c = st.columns(5)
    kpi(c[0], "En línea ahora", int(ses["en_linea"].sum()), f"Sesiones renovadas en los últimos {ventana} min")
    kpi(c[1], "Ingresaron hoy", int((cu["ultimo_acceso"] >= hoy).sum()), "Cuentas cuyo último acceso fue hoy")
    kpi(c[2], "Activos 7 días", int((cu["ultimo_acceso"] >= hoy - pd.Timedelta(days=7)).sum()))
    kpi(c[3], "Activos 30 días", int((cu["ultimo_acceso"] >= hoy - pd.Timedelta(days=30)).sum()))
    kpi(c[4], "Nunca han ingresado", int(cu["ultimo_acceso"].isna().sum()), "Cuentas creadas sin ningún inicio de sesión")
    c = st.columns(5)
    kpi(c[0], "Estudiantes activos", len(act), f"Ciclo {ds['ciclo']}, estado Activo")
    kpi(c[1], "Docentes", len(ds["maestros"]))
    kpi(c[2], "Personal administrativo", len(ds["contables"]))
    pg = ds["pagos"]
    kpi(c[3], "Recaudado mensualidades", f"Q{pg['monto'].sum():,.0f}", f"Ciclo {ds['ciclo']}. Pagos sin monto registrado se valoran con la cuota mensual (Q{ds['cuota']:.0f}).")
    kpi(c[4], "Recaudado extras", f"Q{ds['extras']['monto'].sum():,.0f}")

    a, b = st.columns(2)
    with a:
        if lg.empty:
            st.info("No hay historial de inicios de sesión (ver pestaña **Inicios de sesión**).")
        else:
            barras_dia(lg, "fecha", "rol_txt", f"Inicios de sesión por día (últimos {ds['dias']} días)", ds["dias"])
    with b:
        g = act.groupby("grado").size().reindex(D.GRADOS).fillna(0).reset_index(name="Estudiantes").rename(columns={"grado": "Grado"})
        barras(g, "Grado", "Estudiantes", "Estudiantes activos por grado", orden=D.GRADOS)

    alertas = []
    ids_con_cuenta = set(cu.loc[cu["rol"] == "alumno", "ref_id"].dropna().astype(int))
    sin = act[~act["id"].isin(ids_con_cuenta)]
    if len(sin):
        alertas.append(f"{len(sin)} estudiante(s) activo(s) **sin cuenta de acceso**: " + ", ".join(sin["nombre"].head(5)) + ("…" if len(sin) > 5 else ""))
    huerf = cu[cu["rol"].isna()]
    if len(huerf):
        alertas.append(f"{len(huerf)} cuenta(s) de Auth **sin perfil** (no pueden usar el sistema): " + ", ".join(huerf["email"].head(5)))
    nunca = cu[(cu["rol"] == "alumno") & cu["ultimo_acceso"].isna()]
    if len(nunca):
        alertas.append(f"{len(nunca)} estudiante(s) con cuenta que **nunca ingresaron**.")
    if alertas:
        st.subheader("Para revisar")
        for t in alertas:
            st.warning(t)


def vista_accesos(ds):
    cu, hi, lg = ds["cuentas"], ds["historial"], ds["logins"]
    hoy = D._ahora().normalize()

    st.markdown("##### Último acceso por rol")
    u = cu.copy()
    ul = u["ultimo_acceso"]
    u["Último acceso"] = pd.cut((hoy + pd.Timedelta(days=1) - ul).dt.days.fillna(9999),
                                [-1, 0, 7, 30, 9000, 99999], labels=["Hoy", "Últimos 7 días", "Últimos 30 días", "Hace más de 30 días", "Nunca"])
    g = u.groupby(["Último acceso", "rol_txt"], observed=False).size().reset_index(name="Cuentas").rename(columns={"rol_txt": "Rol"})
    barras(g, "Último acceso", "Cuentas", "Cuentas según su último inicio de sesión", color="Rol", escala=ROL_ESC,
           orden=["Hoy", "Últimos 7 días", "Últimos 30 días", "Hace más de 30 días", "Nunca"])

    st.markdown("##### Historial de inicios de sesión")
    if hi.empty:
        st.info("El historial está vacío. Supabase solo lo guarda en tu base si activas **Authentication → Audit Logs → "
                "“Write audit logs to the database”**. Desde que lo actives, aquí aparecerán los accesos, la hora pico y los usuarios más activos. "
                "Mientras tanto, el panel usa el último acceso de cada cuenta y las sesiones abiertas.")
        return
    a, b = st.columns(2)
    with a:
        barras_dia(lg, "fecha", "rol_txt", "Inicios de sesión por día", ds["dias"])
    with b:
        h = lg.assign(Hora=lg["fecha"].dt.hour).groupby("Hora").size().reindex(range(24), fill_value=0).reset_index(name="Inicios")
        c = alt.Chart(h, title="Inicios de sesión por hora del día (hora de Guatemala)").mark_bar(color=AZUL, cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
            x=alt.X("Hora:O", title=None, axis=alt.Axis(labelAngle=0)), y=alt.Y("Inicios:Q", title=None), tooltip=["Hora", "Inicios"])
        mostrar(c)
    m = lg.assign(Día=lg["fecha"].dt.dayofweek.map(lambda i: DIAS_ES[i]), Hora=lg["fecha"].dt.hour).groupby(["Día", "Hora"]).size().reset_index(name="Inicios")
    heat = alt.Chart(m, title="Mapa de calor: día de la semana × hora").mark_rect(stroke="white", strokeWidth=2).encode(
        x=alt.X("Hora:O", title=None, axis=alt.Axis(labelAngle=0)), y=alt.Y("Día:N", title=None, sort=DIAS_ES, axis=alt.Axis(labelOverlap=False)),
        color=alt.Color("Inicios:Q", scale=alt.Scale(range=["#e8f1fc", "#257de0", "#0b3a73"]), legend=alt.Legend(orient="right")), tooltip=["Día", "Hora", "Inicios"])
    mostrar(heat, 240)

    a, b = st.columns([1, 1.4])
    with a:
        top = lg.groupby(["nombre", "rol_txt"]).size().reset_index(name="Inicios").sort_values("Inicios", ascending=False).head(10)
        st.markdown("**Más inicios de sesión**")
        tabla(top.rename(columns={"nombre": "Usuario", "rol_txt": "Rol"}))
    with b:
        st.markdown("**Bitácora de eventos**")
        f1, f2, f3 = st.columns([1, 1, 1.4])
        roles = f1.multiselect("Rol", sorted(hi["rol_txt"].unique()), key="f_rol")
        acc = f2.multiselect("Evento", sorted(hi["accion"].dropna().unique()), default=["login"], key="f_acc")
        txt = f3.text_input("Buscar usuario", key="f_txt")
        v = hi.copy()
        if roles:
            v = v[v["rol_txt"].isin(roles)]
        if acc:
            v = v[v["accion"].isin(acc)]
        if txt:
            v = v[v["nombre"].fillna("").str.contains(txt, case=False) | v["actor_usuario"].fillna("").str.contains(txt, case=False)]
        out = v[["fecha", "nombre", "rol_txt", "accion", "ip"]].rename(columns={"fecha": "Fecha", "nombre": "Usuario", "rol_txt": "Rol", "accion": "Evento", "ip": "IP"})
        tabla(out.head(1000), column_config={"Fecha": st.column_config.DatetimeColumn(format="DD/MM/YYYY HH:mm")})
        st.caption(f"{len(out):,} evento(s). Se muestran los 1,000 más recientes; el CSV incluye todos.")
        descargar(out.assign(Fecha=out["Fecha"].dt.strftime("%Y-%m-%d %H:%M:%S")), "bitacora_accesos", "dl_hist")
    st.caption("Supabase solo registra inicios de sesión **correctos**; los intentos fallidos no se guardan en la base de datos.")


def render_activos(ses: pd.DataFrame, ventana: int, demo: bool):
    ses = ses.copy()
    ses["en_linea"] = ses["min_inactivo"] <= ventana
    on = ses[ses["en_linea"]]
    c = st.columns(5)
    kpi(c[0], "En línea ahora", len(on), f"Sesión renovada hace ≤ {ventana} min")
    for i, r in enumerate(("alumno", "maestro", "contable", "admin")):
        kpi(c[i + 1], D.ROLES[r], int((on["rol"] == r).sum()))
    st.caption(f"Actualizado {D._ahora():%H:%M:%S}. El sistema renueva el token cada ~hora mientras la pestaña está abierta, "
               f"por eso “en línea” significa una sesión abierta y renovada en los últimos {ventana} min. Una sesión cerrada con «Cerrar sesión» desaparece al instante.")
    if ses.empty:
        st.info("No hay sesiones abiertas.")
        return
    out = ses[["nombre", "rol_txt", "en_linea", "creada", "ultima_actividad", "dispositivo", "ip"]].rename(columns={
        "nombre": "Usuario", "rol_txt": "Rol", "en_linea": "En línea", "creada": "Inició sesión", "ultima_actividad": "Última actividad", "dispositivo": "Dispositivo", "ip": "IP"})
    tabla(out, column_config={"Inició sesión": st.column_config.DatetimeColumn(format="DD/MM HH:mm"), "En línea": st.column_config.CheckboxColumn()})


def vista_activos(api, ds, ventana):
    st.checkbox("Actualizar automáticamente cada 30 s", key="auto")
    auto = st.session_state.get("auto", False)

    def cuerpo():
        rows = ds["sesiones_raw"] if (auto is False or api.demo) else api.rpc("panel_sesiones")
        render_activos(D.armar_sesiones(rows, ds["uid_info"], ventana), ventana, api.demo)

    if auto:
        st.fragment(run_every=30)(cuerpo)()
    else:
        cuerpo()
    st.markdown("##### Cuentas con actividad reciente")
    cu = ds["cuentas"]
    hoy = D._ahora()
    filas = []
    for etiqueta, d in (("Últimas 24 h", 1), ("Últimos 7 días", 7), ("Últimos 30 días", 30)):
        s = cu[cu["ultimo_acceso"] >= hoy - pd.Timedelta(days=d)]
        for r in ("alumno", "maestro", "contable", "admin"):
            filas.append({"Periodo": etiqueta, "Rol": D.ROLES[r], "Cuentas": int((s["rol"] == r).sum())})
    barras(pd.DataFrame(filas), "Periodo", "Cuentas", "Cuentas con inicio de sesión reciente", color="Rol", escala=ROL_ESC, orden=["Últimas 24 h", "Últimos 7 días", "Últimos 30 días"], apilado=False)


def vista_roles(ds):
    cu, hi = ds["cuentas"], ds["logins"]
    n_login = hi.groupby("actor_id").size()
    ult = cu.set_index("user_id")["ultimo_acceso"]
    base = cu.assign(Accesos=cu["user_id"].map(n_login).fillna(0).astype(int))
    pestanas = st.tabs(["Estudiantes", "Docentes", "Personal administrativo", "Administración", "Integridad de cuentas"])

    def buscar(df, key, cols):
        q = st.text_input("Buscar", key=key, placeholder="Nombre, código o usuario")
        return df[df[cols].fillna("").astype(str).apply(lambda s: s.str.contains(q, case=False)).any(axis=1)] if q else df

    with pestanas[0]:
        al = ds["alumnos"].merge(base[base["rol"] == "alumno"][["ref_id", "ultimo_acceso", "Accesos"]], left_on="id", right_on="ref_id", how="left")
        al["Cuenta"] = al["ref_id"].notna().map({True: "Sí", False: "No"})
        c = st.columns(3)
        grado = c[0].multiselect("Grado", D.GRADOS, key="r_g")
        est = c[1].multiselect("Estado", ["Activo", "Suspendido", "Baja"], default=["Activo", "Suspendido"], key="r_e")
        ciclos = sorted(al["ciclo_escolar"].unique())
        cic = c[2].multiselect("Ciclo", ciclos, default=[ds["ciclo"]] if ds["ciclo"] in ciclos else ciclos, key="r_c")
        v = al
        if grado: v = v[v["grado"].isin(grado)]
        if est: v = v[v["estado"].isin(est)]
        if cic: v = v[v["ciclo_escolar"].isin(cic)]
        v = buscar(v, "q_al", ["nombre", "codigo"])
        out = v[["codigo", "nombre", "grado", "ciclo_escolar", "estado", "Cuenta", "ultimo_acceso", "Accesos"]].rename(columns={
            "codigo": "Código", "nombre": "Estudiante", "grado": "Grado", "ciclo_escolar": "Ciclo", "estado": "Estado", "ultimo_acceso": "Último acceso"})
        tabla(out, column_config={"Último acceso": st.column_config.DatetimeColumn(format="DD/MM/YYYY HH:mm")})
        st.caption(f"{len(out)} estudiante(s). «Accesos» cuenta los inicios de sesión del historial de {ds['dias']} días.")
        descargar(out.assign(**{"Último acceso": out["Último acceso"].dt.strftime("%Y-%m-%d %H:%M")}), "estudiantes", "dl_al")

    with pestanas[1]:
        ma = ds["maestros"].merge(base[base["rol"] == "maestro"][["ref_id", "ultimo_acceso", "Accesos"]], left_on="id", right_on="ref_id", how="left")
        ma = buscar(ma, "q_ma", ["nombre_completo", "usuario"])
        out = ma[["usuario", "nombre_completo", "asesoria_grado", "n_asignaciones", "grados_asignados", "secciones", "ultimo_acceso", "Accesos"]].rename(columns={
            "usuario": "Usuario", "nombre_completo": "Docente", "asesoria_grado": "Asesor de", "n_asignaciones": "Asignaciones", "grados_asignados": "Grados", "secciones": "Permisos extra", "ultimo_acceso": "Último acceso"})
        tabla(out, column_config={"Último acceso": st.column_config.DatetimeColumn(format="DD/MM/YYYY HH:mm")})
        descargar(out.assign(**{"Último acceso": out["Último acceso"].dt.strftime("%Y-%m-%d %H:%M")}), "docentes", "dl_ma")

    with pestanas[2]:
        co = ds["contables"].merge(base[base["rol"] == "contable"][["ref_id", "ultimo_acceso", "Accesos"]], left_on="id", right_on="ref_id", how="left")
        out = co[["usuario", "nombre_completo", "creado", "ultimo_acceso", "Accesos"]].rename(columns={"usuario": "Usuario", "nombre_completo": "Nombre", "creado": "Creado", "ultimo_acceso": "Último acceso"})
        out["Creado"] = pd.to_datetime(out["Creado"], utc=True, errors="coerce").dt.tz_convert(D.TZ)
        tabla(out, column_config={"Último acceso": st.column_config.DatetimeColumn(format="DD/MM/YYYY HH:mm"), "Creado": st.column_config.DatetimeColumn(format="DD/MM/YYYY")})

    with pestanas[3]:
        ad = base[base["rol"] == "admin"][["email", "creado", "ultimo_acceso", "Accesos"]].rename(columns={"email": "Cuenta", "creado": "Creada", "ultimo_acceso": "Último acceso"})
        tabla(ad, column_config={"Último acceso": st.column_config.DatetimeColumn(format="DD/MM/YYYY HH:mm"), "Creada": st.column_config.DatetimeColumn(format="DD/MM/YYYY")})

    with pestanas[4]:
        tmp = cu.assign(_con=cu["ultimo_acceso"].notna().astype(int), _uno=1)
        resumen = tmp.groupby("rol_txt", as_index=False)[["_uno", "_con"]].sum().rename(columns={"_uno": "Cuentas", "_con": "Con_acceso"})
        resumen["Nunca ingresaron"] = resumen["Cuentas"].astype(int) - resumen["Con_acceso"].astype(int)
        tabla(resumen.rename(columns={"rol_txt": "Rol", "Con_acceso": "Con algún acceso"}))
        ids = set(cu.loc[cu["rol"] == "alumno", "ref_id"].dropna().astype(int))
        act = ds["alumnos"][(ds["alumnos"]["estado"] != "Baja") & ~ds["alumnos"]["id"].isin(ids)]
        st.markdown(f"**Estudiantes (no Baja) sin cuenta de acceso:** {len(act)}")
        if len(act): tabla(act[["codigo", "nombre", "grado", "estado"]].rename(columns={"codigo": "Código", "nombre": "Estudiante", "grado": "Grado", "estado": "Estado"}))
        idm = set(cu.loc[cu["rol"] == "maestro", "ref_id"].dropna().astype(int))
        sm = ds["maestros"][~ds["maestros"]["id"].isin(idm)]
        st.markdown(f"**Docentes sin cuenta de acceso:** {len(sm)}")
        if len(sm): tabla(sm[["usuario", "nombre_completo"]])
        h = cu[cu["rol"].isna()]
        st.markdown(f"**Cuentas de Auth sin perfil:** {len(h)}")
        if len(h): tabla(h[["email", "creado", "ultimo_acceso"]])
        b = cu[(cu["rol"] == "alumno") & cu["ref_id"].notna() & ~cu["ref_id"].isin(ds["alumnos"]["id"])]
        st.markdown(f"**Cuentas de estudiante cuyo alumno ya no existe:** {len(b)}")
        if len(b): tabla(b[["email", "creado", "ultimo_acceso"]])


def vista_actividad(ds):
    au = ds["auditoria"]
    st.markdown("##### Cambios registrados en la bitácora de auditoría")
    if au.empty:
        st.info("No hay registros de auditoría en el periodo.")
    else:
        a, b = st.columns(2)
        with a:
            barras_dia(au, "fecha", "modulo", f"Cambios por día (últimos {ds['dias']} días)", ds["dias"], escala=alt.Scale(range=[AZUL, NARANJA, AQUA, AMARILLO, "#ee7fac", "#008a17", "#6a4ce2"]))
        with b:
            g = au.groupby(["quien", "rol_txt"]).size().reset_index(name="Cambios").sort_values("Cambios", ascending=False).head(10)
            barras(g.rename(columns={"quien": "Usuario", "rol_txt": "Rol"}), "Usuario", "Cambios", "Quién hizo más cambios", color="Rol", escala=ROL_ESC, horizontal=True, orden="-x")
        c = st.columns(3)
        mods = c[0].multiselect("Módulo", sorted(au["modulo"].unique()), key="a_m")
        acs = c[1].multiselect("Acción", sorted(au["accion"].unique()), key="a_a")
        qq = c[2].text_input("Buscar en detalle o usuario", key="a_q")
        v = au
        if mods: v = v[v["modulo"].isin(mods)]
        if acs: v = v[v["accion"].isin(acs)]
        if qq: v = v[v["detalle"].str.contains(qq, case=False) | v["quien"].str.contains(qq, case=False)]
        out = v[["fecha", "quien", "rol_txt", "modulo", "accion", "detalle"]].rename(columns={"fecha": "Fecha", "quien": "Usuario", "rol_txt": "Rol", "modulo": "Módulo", "accion": "Acción", "detalle": "Detalle"})
        tabla(out.head(1000), column_config={"Fecha": st.column_config.DatetimeColumn(format="DD/MM/YYYY HH:mm")})
        st.caption(f"{len(out):,} registro(s); se muestran 1,000.")
        descargar(out.assign(Fecha=out["Fecha"].dt.strftime("%Y-%m-%d %H:%M:%S")), "auditoria", "dl_au")

    st.markdown("##### Actividad académica y comunicación")
    ta, en, an, le = ds["tareas"], ds["entregas"], ds["anuncios"], ds["lecturas"]
    a, b = st.columns(2)
    with a:
        barras_dia(ta, "fecha_creacion", None, "Tareas creadas por día", ds["dias"])
    with b:
        barras_dia(en, "fecha_entrega", None, "Entregas de estudiantes por día", ds["dias"])
    c = st.columns(4)
    kpi(c[0], "Tareas del ciclo", len(ta))
    kpi(c[1], "Entregas", len(en))
    kpi(c[2], "Entregas calificadas", f"{(en['calificacion'].notna().mean() * 100 if len(en) else 0):.0f}%")
    kpi(c[3], "Anuncios publicados", len(an))
    if len(ta):
        nm = ds["maestros"].set_index("id")["nombre_completo"]
        t = ta.assign(Docente=pd.to_numeric(ta["creado_por"], errors="coerce").map(nm).fillna("(admin / otro)")).groupby("Docente").size().reset_index(name="Tareas").sort_values("Tareas", ascending=False).head(10)
        barras(t, "Docente", "Tareas", "Docentes que más tareas crearon", horizontal=True, orden="-x")
    if len(an):
        lec = le.groupby("anuncio_id").size()
        t = an.assign(Lecturas=an["id"].map(lec).fillna(0).astype(int))[["fecha_creacion", "titulo", "autor_nombre", "Lecturas"]].rename(columns={"fecha_creacion": "Fecha", "titulo": "Anuncio", "autor_nombre": "Autor"})
        tabla(t.sort_values("Fecha", ascending=False), column_config={"Fecha": st.column_config.DatetimeColumn(format="DD/MM/YYYY HH:mm")})


def vista_estadisticas(ds):
    al = ds["alumnos"]
    ci = al[al["ciclo_escolar"] == ds["ciclo"]]
    st.caption(f"Ciclo escolar {ds['ciclo']}")
    a, b = st.columns(2)
    with a:
        g = ci.groupby(["grado", "estado"]).size().reset_index(name="Estudiantes").rename(columns={"grado": "Grado", "estado": "Estado"})
        barras(g, "Grado", "Estudiantes", "Estudiantes por grado y estado", color="Estado", orden=D.GRADOS,
               escala=alt.Scale(domain=["Activo", "Suspendido", "Baja"], range=[AZUL, AMARILLO, NARANJA]))
    with b:
        pg = ds["pagos"]
        activos = int((ci["estado"] == "Activo").sum()) or 1
        m = pg.groupby("mes")["alumno_id"].nunique().reindex(D.MESES, fill_value=0).reset_index()
        m.columns = ["Mes", "Pagaron"]
        m["% de activos"] = (m["Pagaron"] / activos * 100).round(1)
        barras(m, "Mes", "% de activos", "Estudiantes con la mensualidad pagada, por mes (% de activos)", orden=D.MESES, fmt=".1f")
    a, b = st.columns(2)
    with a:
        r = ds["pagos"].groupby("mes")["monto"].sum().reindex(D.MESES, fill_value=0).reset_index()
        r.columns = ["Mes", "Quetzales"]
        barras(r, "Mes", "Quetzales", "Recaudación de mensualidades por mes (Q)", orden=D.MESES, fmt=",.0f")
    with b:
        e = ds["extras"].groupby("concepto")["monto"].sum().reset_index().rename(columns={"concepto": "Concepto", "monto": "Quetzales"}).sort_values("Quetzales", ascending=False)
        barras(e, "Concepto", "Quetzales", "Pagos extras por concepto (Q)", fmt=",.0f")

    no = ds["notas"]
    if no.empty:
        st.info("Sin notas en este ciclo.")
        return
    a, b = st.columns(2)
    with a:
        p = no.groupby(["materia", "bimestre"])["valor"].mean().round(1).reset_index()
        p["Bimestre"] = "Bimestre " + p["bimestre"].astype(int).astype(str)
        barras(p.rename(columns={"materia": "Materia", "valor": "Promedio"}), "Materia", "Promedio", "Promedio de notas por materia y bimestre", color="Bimestre", fmt=".1f", apilado=False)
    with b:
        ap = no.dropna(subset=["grado"]).assign(ok=lambda d: d["valor"] >= 60).groupby("grado")["ok"].mean().mul(100).round(1).reindex(D.GRADOS).dropna().reset_index()
        ap.columns = ["Grado", "% aprobación"]
        barras(ap, "Grado", "% aprobación", "Porcentaje de notas aprobadas (≥ 60) por grado", orden=D.GRADOS, fmt=".1f")
    t = no.groupby("bimestre").agg(Registros=("valor", "size"), Promedio=("valor", "mean")).round(1).reset_index().rename(columns={"bimestre": "Bimestre"})
    tabla(t)


# ---------------------------------------------------------------- principal
def principal():
    api = st.session_state["api"]
    with st.sidebar:
        st.markdown("### Colegio Mixto Belén")
        st.caption("Modo demostración (datos ficticios)" if api.demo else f"Conectado como {api.email}")
        anio = pd.Timestamp.now().year
        act = ciclo_activo(api, "demo" if api.demo else api.uid)
        opciones = sorted({str(anio + 1), str(anio), str(anio - 1), str(anio - 2)} | ({act} if act.isdigit() else set()), reverse=True)
        ciclo = st.selectbox("Ciclo escolar", opciones, index=opciones.index(act) if act in opciones else opciones.index(str(anio)),
                             help="Por defecto, el ciclo activo configurado en el sistema. Filtra pagos, notas, tareas y estadísticas")
        dias = st.select_slider("Historial a analizar (días)", [7, 14, 30, 60, 90, 180], value=60)
        ventana = st.slider("«En línea» = actividad en los últimos (min)", 15, 240, 75, step=15)
        if st.button("🔄 Actualizar datos"):
            cargar.clear()
            st.rerun()
        if st.button("Cerrar sesión"):
            api.logout()
            st.session_state.clear()
            st.rerun()

    with st.spinner("Cargando datos del sistema..."):
        ds, avisos = cargar(api, api.uid if not api.demo else "demo", ciclo, dias, st.session_state.get("version", 0))
    # el ciclo activo configurado en el sistema puede ser distinto del año actual
    act_cfg = str(ds["cfg"].get("colegio_ciclo_activo", "")).strip('"')
    st.title("📊 Panel de monitoreo")
    st.markdown(f'<p class="sub">Datos cargados a las {ds["cargado"]:%H:%M:%S}'
                + (f' · ciclo activo en el sistema: <b>{act_cfg}</b>' if act_cfg else "") + "</p>", unsafe_allow_html=True)
    if "cuentas" in avisos or "sesiones" in avisos or "historial" in avisos:
        st.error("Faltan las funciones SQL del panel. Ejecuta **panel-admin.sql** en el SQL Editor de Supabase y pulsa «Actualizar datos». "
                 f"Detalle: {avisos.get('cuentas') or avisos.get('sesiones') or avisos.get('historial')}")
    otros = {k: v for k, v in avisos.items() if k not in ("cuentas", "sesiones", "historial")}
    if otros:
        with st.expander(f"⚠ {len(otros)} consulta(s) con error"):
            for k, v in otros.items():
                st.write(f"**{k}**: {v}")

    ses = D.armar_sesiones(ds["sesiones_raw"], ds["uid_info"], ventana)
    t = st.tabs(["Resumen", "Inicios de sesión", "Usuarios activos", "Usuarios por rol", "Actividad", "Estadísticas"])
    for i, (fn, args) in enumerate([(vista_resumen, (ds, ses, ventana)), (vista_accesos, (ds,)), (vista_activos, (api, ds, ventana)),
                                    (vista_roles, (ds,)), (vista_actividad, (ds,)), (vista_estadisticas, (ds,))]):
        with t[i]:
            try:
                fn(*args)
            except Exception as e:  # noqa: BLE001  (se muestra el detalle real en vez del mensaje oculto de Streamlit)
                import traceback
                st.error(f"Esta pestaña tuvo un error: {type(e).__name__}: {e}")
                st.code(traceback.format_exc()[-1500:])


if "api" not in st.session_state:
    vista_login()
else:
    principal()

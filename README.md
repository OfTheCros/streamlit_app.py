# Panel de monitoreo · Colegio Mixto Belén

Página web aparte (hecha con Python + Streamlit) que se conecta a la misma base de Supabase del sistema escolar
y muestra inicios de sesión, usuarios en línea, listados por rol, actividad y estadísticas. **Solo lee datos.**

## Puesta en marcha (3 pasos)
1. **Supabase → SQL Editor:** pega y ejecuta `panel-admin.sql` (crea 3 funciones de solo lectura que solo el admin puede usar).
2. **Supabase → Authentication → Audit Logs:** activa *Write audit logs to the database* (sin esto no hay historial de accesos, solo "último acceso" y sesiones abiertas).
3. En tu computadora:
   ```
   pip install -r requirements.txt
   streamlit run app.py
   ```
   Entra con usuario `admin` y la contraseña del administrador del sistema.

El botón **Ver demostración** muestra el panel con datos ficticios, sin conectarse.

## Configuración
Por defecto usa la URL y la clave pública (publishable) que ya están en `db.js`. Para cambiarlas: variables de entorno o
`.streamlit/secrets.toml` (ver `secrets.toml.example`) con `SUPABASE_URL` y `SUPABASE_ANON_KEY`.
Nunca pongas aquí la clave `service_role`: el panel no la necesita.

## Publicarlo
Streamlit Community Cloud (gratis, desde un repositorio de GitHub) o cualquier servidor con Python. Netlify solo sirve páginas estáticas, no ejecuta este panel.
Como la página pide la contraseña del admin, ponla detrás de HTTPS y no compartas el enlace.

## Límites conocidos
- Supabase solo guarda inicios de sesión **correctos**, no intentos fallidos.
- "En línea" = sesión abierta con token renovado en los últimos N minutos (el sistema renueva cada ~1 h).
- Las consultas leen hasta 1,000 filas por página; si tu proyecto tiene un *Max rows* menor en Settings → API, súbelo a 1000 o más.

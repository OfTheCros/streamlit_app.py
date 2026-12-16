"""Cliente mínimo de Supabase (Auth + REST + RPC) usando solo `requests`.

No usa la clave service_role: el panel inicia sesión como administrador del colegio y
las políticas RLS del propio sistema deciden qué puede leer.
"""
from __future__ import annotations

import threading
import time

import requests


class ApiError(Exception):
    pass


class SupabaseAPI:
    demo = False

    def __init__(self, url: str, key: str):
        self.url = url.rstrip("/")
        self.key = key
        self.s = requests.Session()
        self.access = self.refresh = self.uid = self.email = None
        self.exp = 0.0
        self._lock = threading.Lock()

    # La app del colegio antepone "CMB::" a toda contraseña (ver DB.pw en db.js)
    @staticmethod
    def pw(p: str) -> str:
        return "CMB::" + str(p or "")

    @staticmethod
    def _msg(r: requests.Response) -> str:
        try:
            j = r.json()
            return str(j.get("error_description") or j.get("msg") or j.get("message") or j.get("error") or j)[:300]
        except Exception:
            return f"HTTP {r.status_code}: {r.text[:200]}"

    def _token(self, grant: str, payload: dict) -> None:
        r = self.s.post(f"{self.url}/auth/v1/token", params={"grant_type": grant}, json=payload,
                        headers={"apikey": self.key, "Content-Type": "application/json"}, timeout=30)
        if r.status_code != 200:
            raise ApiError(self._msg(r))
        d = r.json()
        self.access, self.refresh = d["access_token"], d.get("refresh_token")
        self.uid, self.email = d["user"]["id"], d["user"].get("email")
        self.exp = time.time() + int(d.get("expires_in", 3600))

    def login(self, usuario: str, password: str) -> None:
        u = (usuario or "").strip().lower()
        if u not in ("admin", "admin@cmb.local"):
            raise ApiError('Este panel es solo para el administrador (usuario "admin").')
        try:
            self._token("password", {"email": "admin@cmb.local", "password": self.pw(password)})
        except ApiError:
            raise ApiError("Usuario o contraseña incorrectos.")
        perfil = self.select("perfiles", "rol", {"id": f"eq.{self.uid}"})
        if not perfil or perfil[0].get("rol") != "admin":
            self.logout()
            raise ApiError("La cuenta no tiene rol de administrador.")

    def asegurar(self) -> None:
        """Renueva el token si le queda poco tiempo (llamar antes de cargas en paralelo)."""
        if self.refresh and self.exp - time.time() < 120:
            with self._lock:
                self._token("refresh_token", {"refresh_token": self.refresh})

    def logout(self) -> None:
        try:
            if self.access:
                self.s.post(f"{self.url}/auth/v1/logout", headers={"apikey": self.key, "Authorization": f"Bearer {self.access}"}, timeout=10)
        except Exception:
            pass
        self.access = self.refresh = None

    def _req(self, method: str, path: str, params=None, json=None) -> requests.Response:
        for intento in (0, 1):
            h = {"apikey": self.key, "Authorization": f"Bearer {self.access}", "Content-Type": "application/json"}
            r = self.s.request(method, self.url + path, params=params, json=json, headers=h, timeout=60)
            if r.status_code == 401 and intento == 0 and self.refresh:
                with self._lock:
                    self._token("refresh_token", {"refresh_token": self.refresh})
                continue
            break
        if r.status_code >= 400:
            raise ApiError(self._msg(r))
        return r

    def select(self, tabla: str, cols: str = "*", filtros: dict | None = None, orden: str | None = None,
               paso: int = 1000, limite: int | None = None) -> list[dict]:
        out: list[dict] = []
        off = 0
        while True:
            p = {"select": cols, "limit": paso, "offset": off, **(filtros or {})}
            if orden:
                p["order"] = orden
            rows = self._req("GET", f"/rest/v1/{tabla}", params=p).json()
            out += rows
            if len(rows) < paso or (limite and len(out) >= limite):
                break
            off += paso
        return out[:limite] if limite else out

    def rpc(self, fn: str, args: dict | None = None, paso: int = 1000, limite: int | None = None) -> list[dict]:
        out: list[dict] = []
        off = 0
        while True:
            rows = self._req("POST", f"/rest/v1/rpc/{fn}", params={"limit": paso, "offset": off}, json=args or {}).json()
            out += rows
            if len(rows) < paso or (limite and len(out) >= limite):
                break
            off += paso
        return out[:limite] if limite else out

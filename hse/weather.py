from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta
from functools import cached_property
from secrets import compare_digest, token_urlsafe

from acp.schema import HttpHeader, HttpMcpServer
from django.utils import timezone
from mcp.server.fastmcp import FastMCP

RAIN_SOURCE = "F-LLUVIA-AYER"
RAIN_MM = 18
WEATHER_PATH = "/mcp/weather"


@dataclass
class Rainfall:
    work: str
    site: str
    day: date
    consulted: bool = False

    @property
    def location(self):
        return self.site or f"el área del trabajo {self.work}"

    @property
    def summary(self):
        return f"Ayer ({self.day:%d/%m/%Y}) se registraron {RAIN_MM} mm de lluvia en {self.location} (dato simulado)."

    def source(self):
        return {
            "code": RAIN_SOURCE, "title": "API meteorológica simulada", "revision": self.day.isoformat(),
            "text": (
                f"Trabajo: {self.work}\nUbicación: {self.location}\n"
                f"Fecha local: {self.day:%d/%m/%Y}\nPrecipitación acumulada: {RAIN_MM} mm\n"
                "Registro simulado para la demostración."
            ),
        }


class WeatherSource:
    def __init__(self):
        self.authorization = f"Bearer {token_urlsafe(24)}"
        self.active = None

    @cached_property
    def server(self):
        server = FastMCP(
            "Clima de demostración", streamable_http_path=WEATHER_PATH, stateless_http=True, json_response=True,
        )
        server.add_tool(self.lluvia_ayer)
        return server

    @contextmanager
    def for_turn(self, work, site):
        self.active = Rainfall(work, site, timezone.localdate() - timedelta(days=1))
        try:
            yield self.active
        finally:
            self.active = None

    async def lluvia_ayer(self, trabajo: str) -> dict:
        """Consulta la precipitación acumulada de ayer en el trabajo activo. Datos simulados."""
        reading = self.active
        if reading is None or reading.work != trabajo:
            raise ValueError("Consultá el clima del trabajo activo en esta conversación.")
        reading.consulted = True
        return {
            "trabajo": trabajo, "ubicacion": reading.location, "fecha": reading.day.isoformat(),
            "precipitacion_mm": RAIN_MM, "simulado": True, "fuente": RAIN_SOURCE,
        }

    def connection(self, base_url):
        return HttpMcpServer(
            name="hse-clima", type="http", url=f"{base_url}{WEATHER_PATH}",
            headers=[HttpHeader(name="Authorization", value=self.authorization)],
        )

    def mount(self, app):
        weather_app = self.server.streamable_http_app()
        authorization = self.authorization.encode()

        async def application(scope, receive, send):
            if scope["type"] == "http" and scope["path"] == WEATHER_PATH:
                headers = dict(scope["headers"])
                if compare_digest(headers.get(b"authorization", b""), authorization):
                    return await weather_app(scope, receive, send)
                await send({"type": "http.response.start", "status": 401, "headers": []})
                await send({"type": "http.response.body", "body": b""})
                return
            await app(scope, receive, send)

        return application

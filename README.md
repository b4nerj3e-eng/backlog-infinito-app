# Backlog Infinito

Gestor personal de la colección de juegos: pendientes, wishlist, listas, subgéneros,
duraciones de HowLongToBeat y, sobre todo, **carriles**: los huecos de "jugando" con
su cola y la fecha en que acabará cada juego.

Son dos piezas:

- **Servidor** (`server/`): Python + FastAPI + SQLite en un contenedor Docker. Guarda
  la colección y consulta IGDB, HowLongToBeat y SteamGridDB, y guarda sus datos en caché.
- **App Android y web** (Compose Multiplatform, mismo código): hablan solo con el servidor. La APK y la web se publican en la Release «ultima».

## Puesta en marcha en el servidor

```bash
git clone https://github.com/b4nerj3e-eng/backlog-infinito-app.git
cd backlog-infinito-app
cp .env.example .env
nano .env                      # token, IGDB y SteamGridDB
docker compose up -d --build
curl http://127.0.0.1:8787/health   # → {"ok":true}
```

Para el token: `openssl rand -hex 32`. Es el que pondrás luego en la app.

La base de datos queda en `./data/backlog.db`. Haz copia de esa carpeta y no pierdes nada.

### Proxy inverso

El contenedor escucha en `127.0.0.1:8787`. Publica ese puerto igual que FreshRSS, con
HTTPS. Ejemplos:

**Nginx / Nginx Proxy Manager** (host `juegos.tudominio`, destino `http://127.0.0.1:8787`):

```nginx
location / {
    proxy_pass http://127.0.0.1:8787;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    client_max_body_size 20m;   # para subir el Excel y los CSV
}
```

**Caddy**:

```
juegos.tudominio {
    reverse_proxy 127.0.0.1:8787
}
```

Si tu proxy corre también en Docker (Nginx Proxy Manager, Traefik…), `127.0.0.1` no
llega al host: quita `ports:` del `docker-compose.yml`, mete el servicio en la red del
proxy y apunta a `http://backlog-infinito:8787`.

Todo lo que cuelga de `/api` pide la cabecera `Authorization: Bearer <token>`.
`/health` es público para el chequeo del proxy.

## Importar Infinite Backlog y el Excel de carriles

Deja los tres CSV exportados de Infinite Backlog y el Excel en `./import/` y ejecuta:

```bash
docker compose exec backlog-infinito python -m app.cli importar \
  --ib /import --excel /import/Backlog_Carrilesv4.xlsx
docker compose exec backlog-infinito python -m app.cli rellenar
```

- `importar` lee `*GameCollection*.csv`, `*Wishlist*.csv` y `*Lists*.csv`, y del Excel
  las hojas Carriles, Reserva + Wishlist y las horas al día de Resumen. Se puede repetir:
  actualiza en lugar de duplicar, y las colas de los carriles se rehacen desde el Excel.
- `rellenar` trae de IGDB portada, fondo, capturas, vídeos, géneros, temas, estudio y
  juegos parecidos; de HowLongToBeat las tres duraciones (si HLTB falla usa las de IGDB);
  y de SteamGridDB portada vertical y fondo. La primera vez tarda unos minutos.

También se puede subir desde la app (o con curl) a `POST /api/import/infinite-backlog`
y `POST /api/import/carriles`.

## Cómo se calculan las fechas

Igual que en el Excel: cada carril avanza a *horas al día ÷ número de carriles*.
Cada juego dura sus horas restantes (tu estimación, o HLTB historia si no hay, menos
lo jugado) a esa velocidad. Con tus datos del 12 de diciembre salen las mismas fechas
que en la hoja Resumen.

## API

Con el servidor arrancado, la documentación interactiva está en `/docs`. Lo principal:

| Ruta | Para qué |
| --- | --- |
| `GET /api/lanes` | Carriles, cola, fechas de fin, previsión del backlog |
| `POST /api/lanes/items/{id}/done` | Marca terminado: entra el siguiente de la cola |
| `PUT /api/lanes/{code}/order` | Reordena una cola |
| `GET /api/lanes/{code}/suggestions` | Reserva y Wishlist que no repiten subgénero |
| `GET /api/games` | Colección agrupada (`group`) y ordenada (`sort=hltb`…) |
| `GET /api/games/{id}` | Ficha completa |
| `POST /api/games` | Añadir a colección, wishlist, reserva o carril |
| `PATCH /api/games/{id}/entry` | Estado, horas, subgénero, etiquetas, notas |
| `GET /api/search?q=` | Buscar en IGDB |
| `GET/PUT /api/settings` | Horas al día |

## Desarrollo

```bash
cd server
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest
BI_API_TOKEN=dev uvicorn app.main:app --reload --port 8787
```

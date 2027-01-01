# Hash

Aplicación Django para registrar hashes de archivos, gestionar custodias y emitir actas PDF. `core` gestiona formularios y archivos; `reports` genera los PDF con ReportLab. SQLite guarda los registros, no el contenido de los archivos.

Las pantallas piden sesión y envían a `/api-auth/login/` (ingreso de DRF), que acepta cualquier usuario activo y vuelve a la página pedida. El admin sigue siendo solo para personal. Tras 5 fallos del mismo usuario el ingreso (también el de `/admin/`) se bloquea 15 minutos; la cuenta vive en `datos/cache`, compartida entre procesos. Cerrar sesión es un POST a `/logout/`.

## Desarrollo y pruebas

Desde `hash-web/` (Windows/Bash):

- `DEBUG=True .venv/Scripts/python.exe manage.py runserver` o F5 en VS Code.
- `DEBUG=True .venv/Scripts/python.exe manage.py test` ejecuta la suite en una base de prueba.
- Para QA sin tocar la base real, usar `DEBUG=True .venv/Scripts/python.exe manage.py testserver D:/Repositorio/tester-hub/escenarios/fixtures/hash.json --addrport 127.0.0.1:8791 --noinput`. Desde Tester Hub: `npm run probar -- hash --url http://127.0.0.1:8791`.

## Configuración

- `DEBUG`: `False` por defecto; `True` solo para desarrollo local.
- `DATABASE_PATH`: archivo SQLite. En Docker apunta al volumen `hash_datos`, para que la base sobreviva al recrear el contenedor.
- `SECRET_KEY`: variable de entorno obligatoria con `DEBUG=False` y para Docker Compose. No guardar el valor en Git.
- `ALLOWED_HOSTS`: lista separada por comas; por defecto, `localhost,127.0.0.1`.

# Qualifier en local, con Docker

Todo el producto en una sola máquina: base de datos, Auth y Storage (Supabase),
el motor de reglas (`grading-engine`), el orquestador de IA (`ai-orchestrator`)
y la aplicación (`web`).

Existe porque el 2026-11-29 GitHub suspendió la cuenta desde la que Render
despliega. Sin GitHub no se puede promover a `main`, así que el entorno
desplegado se queda donde está. Esto lo reemplaza mientras tanto.

- **Base de datos:** la crea la CLI de Supabase con todas las migraciones de
  `db/` y el seed.
- **Servicios:** se construyen con los mismos `Dockerfile` que usa Render.

## Qué necesitas (una vez)

1. **WSL 2.** Mira primero si ya está: `wsl --status` debe decir
   `Default Version: 2`. Si no, en PowerShell **como administrador**, y luego
   reinicia:

   ```powershell
   wsl --install
   ```

2. **Docker Desktop.** En PowerShell normal; el instalador pide permiso de
   administrador él mismo:

   ```powershell
   winget install -e --id Docker.DockerDesktop
   ```

   Si responde «winget is not recognized», winget sí está instalado pero su
   carpeta no está en el `PATH`. Llámalo por su ruta:

   ```powershell
   & "$env:LOCALAPPDATA\Microsoft\WindowsApps\winget.exe" install -e --id Docker.DockerDesktop
   ```

   O descarga el instalador desde
   https://www.docker.com/products/docker-desktop/.

   Al terminar, cierra sesión en Windows y vuelve a entrar (o reinicia). Abre
   Docker Desktop, acepta sus términos (gratis para uso personal y empresas
   pequeñas) y espera a que diga *Engine running*. En *Settings › Resources*
   conviene darle al menos 6 GB de memoria.

3. **Node.js 20 o más nuevo.** Ya está instalado en esta máquina.

Espacio aproximado: unos 10 GB entre imágenes y datos.

## Primera vez

```powershell
cd C:\Users\Sebas\Documents\projects\Qualifier\local
Copy-Item env.example .env
notepad .env
.\qualifier.ps1 up
.\qualifier.ps1 accounts
```

- **`.env`:** pon tu `ANTHROPIC_API_KEY`. Sin ella todo arranca, pero no se
  lee ningún documento ni se puntúa ninguna solicitud.
- **`up`:** la primera vez tarda unos 5–15 minutos, porque descarga imágenes
  y construye los servicios. Las siguientes, menos de un minuto.
- **`accounts`:** crea las 7 cuentas del personal, con la contraseña de QA
  (`TEST_ACCOUNTS_PASSWORD` en el `.env` de la raíz) o, si no está, con la que
  escribas.

Luego abre http://localhost:3000 y entra, por ejemplo, con
`admin-seguros@claude.test` y esa contraseña. Las otras cuentas:

| Cuenta | Rol | Empresa |
| --- | --- | --- |
| `superadmin@claude.test` | superadministrador | todas |
| `admin-seguros@claude.test` | administrador | Seguros |
| `underwriter-seguros@claude.test` | analista | Seguros |
| `agent-seguros@claude.test` | ejecutivo | Seguros |
| `admin-medico@claude.test` | administrador | Médico |
| `underwriter-medico@claude.test` | analista | Médico |
| `agent-medico@claude.test` | ejecutivo | Médico |

Si Windows no deja correr el script («running scripts is disabled»):

```powershell
powershell -ExecutionPolicy Bypass -File .\qualifier.ps1 up
```

## Uso diario

| Comando | Qué hace |
| --- | --- |
| `.\qualifier.ps1 up` | Levanta todo. |
| `.\qualifier.ps1 down` | Lo detiene. Los datos se conservan. |
| `.\qualifier.ps1 status` | Qué está corriendo. |
| `.\qualifier.ps1 logs` / `logs web` | Registros de todos los servicios, o de uno. |
| `.\qualifier.ps1 rebuild` / `rebuild web` | Tras cambiar código o `.env`: reconstruye y reinicia. |
| `.\qualifier.ps1 accounts` | Crea las cuentas del personal que falten. |
| `.\qualifier.ps1 reset` | Borra **todos** los datos locales y recrea la base. Pide confirmación. |
| `.\qualifier.ps1 test` | Corre las pruebas de la base (pgTAP, las mismas de CI). No deja datos. |

## Pruebas

- **La base de pruebas es la de Supabase local.**
  - Las pruebas de `db` corren contra ella con `.\qualifier.ps1 test`. Cada
    archivo se deshace al terminar.
  - Para empezar de cero: `.\qualifier.ps1 reset` y luego `accounts`.
- **Las cuentas `@claude.test`:** `accounts` toma la contraseña de
  `TEST_ACCOUNTS_PASSWORD` en el `.env` de la raíz del workspace, el mismo que
  usa la QA. Sin esa variable, la pide.
- **La suite de QA** (`qa/2026-11-26-suite`) apunta a local con
  `QA_BASE_URL`:

  ```powershell
  $env:QA_BASE_URL = 'http://localhost:3000'
  node ..\qa\2026-11-26-suite\run_suite.mjs auth seguros --auth C:\qa-auth
  ```

  Usa una carpeta `--auth` distinta de la de producción: las sesiones de un
  entorno no sirven en el otro.

## Direcciones

| | |
| --- | --- |
| Aplicación | http://localhost:3000 |
| Supabase Studio (la base, con interfaz) | http://127.0.0.1:54323 |
| Correos de Auth (bandeja de prueba) | http://127.0.0.1:54324 |
| Orquestador | http://127.0.0.1:4002/health |
| Motor de reglas | http://127.0.0.1:4001/health |

- **`web`, el orquestador y el motor:** escuchan solo en esta máquina
  (`127.0.0.1`).
- **Supabase (54321–54324):** la CLI publica sus puertos en todas las
  interfaces (comprobado el 2026-11-29). Eso incluye la base, con su contraseña
  por defecto (`postgres`).
  - Hoy no se puede entrar desde otra máquina: el firewall de Windows bloquea
    la entrada en una red «Pública» mientras no exista una regla que deje pasar
    a Docker. Si Windows pregunta si permite a Docker en la red, responde
    **Cancelar**.
  - Para cerrarlo del todo: en Docker Desktop, *Settings › Docker Engine*,
    agrega `"ip": "127.0.0.1"` al JSON, aplica y corre `.\qualifier.ps1 down`
    y luego `up`. Desde entonces, todo contenedor que no diga otra cosa
    publica solo en `127.0.0.1`. Aún no se ha probado en esta máquina:
    compruébalo con `Get-NetTCPConnection -State Listen -LocalPort 54322`.

## Qué funciona y qué no

- **Funciona:**
  - registrar clientes y solicitudes;
  - subir documentos en la zona única, con su clasificación y su lectura
    (con `ANTHROPIC_API_KEY`);
  - reglas, puntuación, casos, decisiones, la carta impresa;
  - privacidad, perfiles del cliente, búsqueda de texto;
  - el enlace de consentimiento, con el captcha de prueba de Cloudflare.
- **Espera en la bandeja de salida:** las cartas por correo y los avisos de
  privacidad, salvo que pongas `MAIL_API_KEY` y `MAIL_FROM` de Resend en
  `.env`.
- **No está configurado:**
  - WhatsApp;
  - la búsqueda semántica (Voyage AI);
  - el antivirus.

  Igual que en producción hoy.
- **Datos:** son solo locales, en volúmenes de Docker. Producción
  (`jskuoazhcgfyetxrmxyi`) no se toca, y este orquestador nunca apunta a ella.

## Si algo falla

- **«Docker no responde»:** abre Docker Desktop y espera a *Engine running*.
- **«docker no se reconoce» justo después de instalarlo:** cierra y abre la
  terminal (o el editor) para que tome el PATH nuevo.
- **`Rate exceeded` al descargar imágenes:** el registro de Supabase
  (`public.ecr.aws`) limita las descargas anónimas. La CLI reintenta sola; si
  aun así se rinde, espera unos minutos y corre `up` otra vez. Lo descargado
  se conserva.
- **Un puerto ocupado** (3000, 4001, 4002, 54321–54324): cierra lo que lo use.
  Suele ser un `npm run dev` o el arnés de pruebas (`npm run e2e:stop` en
  `web`).
- **`supabase start` falla al aplicar una migración:** corre `.\qualifier.ps1
  reset` y mira el mensaje. Las migraciones son las mismas que pasan en CI.
- **La aplicación no carga tras `up`:** mira `.\qualifier.ps1 logs web` y
  `logs ai-orchestrator`.
- **Cambiaste `.env`:** corre `.\qualifier.ps1 rebuild`. Las variables se leen
  al crear los contenedores.

## Git sin GitHub

Los commits locales siguen funcionando. Para no tener una sola copia hasta que
se resuelva la cuenta, haz un respaldo por repo, o agrega un remoto nuevo
(GitLab, Bitbucket) y empuja allí:

```powershell
git -C ..\web bundle create ..\..\qualifier-web.bundle --all
```

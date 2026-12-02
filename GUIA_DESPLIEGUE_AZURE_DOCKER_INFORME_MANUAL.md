# ☁️ GUÍA TÉCNICA DE DESPLIEGUE EN LA NUBE (AZURE VM + DOCKER + HTTPS)
**Proyecto:** GuardianPay – Billetera Digital & Motor Antifraude con IA  
**Propósito del documento:** Documentación técnica detallada de la infraestructura cloud, contenedorización con Docker Compose, dominio DNS, cifrado HTTPS, conexión en MySQL Workbench y textos listos para incorporar en el **Informe Final** y en el **Manual de Usuario**.

---

## 1. Resumen de la Infraestructura Desplegada

Para llevar **GuardianPay** desde un entorno local de desarrollo hacia un entorno productivo accesible desde cualquier computadora o teléfono móvil por Internet, se desplegó la arquitectura completa en **Microsoft Azure** mediante **contenedores Docker** orquestados con **Docker Compose** y cifrado **HTTPS automático**.

```text
  [Navegador PC / Celular con Cámara 3D]
                    │
                    │  HTTPS (Puerto 443 · Certificado SSL Let's Encrypt)
                    ▼
     https://guardianpay-g3.duckdns.org
        (DuckDNS → IP Pública 158.23.21.237)
                    │
                    ▼
  ┌─────────────────────────────────────────────────────────┐
  │       VM AZURE: vm-guardianpay (Ubuntu 24.04 LTS)       │
  │                                                         │
  │   ┌─────────────────────────────────────────────────┐   │
  │   │  Contenedor 4: guardianpay_caddy (caddy:2-alpine)│   │
  │   │  • Escucha puertos 80 y 443                     │   │
  │   │  • Genera y renueva SSL gratuito (Let's Encrypt)│   │
  │   │  • Reenvía IP real vía X-Forwarded-For          │   │
  │   └───────────────────────┬─────────────────────────┘   │
  │                           ▼                             │
  │   ┌─────────────────────────────────────────────────┐   │
  │   │  Contenedor 3: guardianpay_frontend (Nginx)     │   │
  │   │  • Sirve SPA React 18 compilada con Vite        │   │
  │   │  • Proxy interno /api/* y /health → backend:8000│   │
  │   └───────────────────────┬─────────────────────────┘   │
  │                           ▼                             │
  │   ┌─────────────────────────────────────────────────┐   │
  │   │  Contenedor 2: guardianpay_backend (FastAPI)    │   │
  │   │  • Python 3.12 + Scikit-Learn + Joblib (.pkl)   │   │
  │   │  • Modelo Random Forest v3.0.0 (ROC-AUC 0.948)  │   │
  │   │  • Auto-migración de esquema vía init_db.py     │   │
  │   └───────────────────────┬─────────────────────────┘   │
  │                           ▼                             │
  │   ┌─────────────────────────────────────────────────┐   │
  │   │  Contenedor 1: guardianpay_mysql (mysql:8.0)    │   │
  │   │  • Carga inicial: guardianpay_backup.sql        │   │
  │   │  • Volumen persistente: guardianpay_mysql_data  │   │
  │   │  • Puerto mapeado 3312:3306 (Workbench remoto)  │   │
  │   └─────────────────────────────────────────────────┘   │
  └─────────────────────────────────────────────────────────┘
```

---

## 2. Especificaciones de la Máquina Virtual en Azure

La infraestructura se aprovisionó de forma independiente en la nube de Microsoft Azure bajo una suscripción académica:

| Parámetro de Azure | Configuración Exacta Implementada | Justificación Técnica |
| :--- | :--- | :--- |
| **Suscripción** | `Azure for Students` | Crédito académico de estudiante. |
| **Grupo de Recursos** | `rg-guardianpay-prod` | Aislamiento lógico exclusivo para los recursos de GuardianPay. |
| **Nombre de la VM** | `vm-guardianpay` | Servidor virtual dedicado. |
| **Región** | `Mexico Central` | Región con disponibilidad y cuota habilitada. |
| **Tamaño (SKU)** | `Standard_B2as_v2` | **2 vCPUs** y **8 GiB de RAM** (~7.7 GiB útiles en Linux), ideal para ejecutar MySQL 8.0, FastAPI + Scikit-Learn, Nginx y Caddy con holgura. |
| **Sistema Operativo** | `Ubuntu Server 24.04 LTS` (`x64 Gen2`) | Distribución estable con soporte nativo para Docker Engine. |
| **Disco del SO** | `StandardSSD_LRS` (30 GiB SSD Estándar) | Balance entre rendimiento I/O y optimización de costos cuando la VM está detenida. |
| **Tipo de Seguridad** | `Estándar` | Compatibilidad total con discos y tamaños de la serie `B2as_v2`. |
| **Dirección IP Pública** | `158.23.21.237` (IP privada `172.16.0.4`) | Punto de enlace de red pública para DNS y SSH. |
| **Subdominio HTTPS** | `guardianpay-g3.duckdns.org` | DNS dinámico gratuito apuntando a `158.23.21.237`. |
| **Costo de Cómputo** | `0,0827 USD/hora` (solo encendida) | Se detiene/desasigna desde el Portal de Azure fuera de horario de pruebas para conservar crédito. |

### Reglas de Red (Network Security Group - NSG)
| Puerto | Protocolo | Acción | Finalidad |
| :---: | :---: | :---: | :--- |
| **`22`** | TCP | Permitir | Acceso administrativo remoto por **SSH** (`azureuser@158.23.21.237`) y actualización continua desde Git. |
| **`80`** | TCP | Permitir | Validación HTTP-01 de **Let's Encrypt** y redirección automática hacia HTTPS. |
| **`443`** | TCP | Permitir | Tráfico web cifrado **HTTPS** (obligatorio para activar cámara web MediaPipe y GPS en navegadores móviles). |
| **`3312`** | TCP | Opcional | Conexión remota de auditoría desde **MySQL Workbench** (`158.23.21.237:3312`). *(Por seguridad permanece cerrado hasta habilitarlo en el NSG cuando se requiera inspeccionar la BD).* |

---

## 3. Detalle Técnico de la Contenedorización (Archivos Docker)

Los archivos creados en el repositorio (rama `feature/incremento-3-geo-biometria`, commit `1e80455`) permiten levantar exactamente el mismo entorno tanto en una PC local (Docker Desktop) como en producción (Azure VM):

### 3.1 Backend ([backend/Dockerfile](file:///e:/INNOVACION/GuardianPayV1/backend/Dockerfile) y [backend/.dockerignore](file:///e:/INNOVACION/GuardianPayV1/backend/.dockerignore))
* Imagen base: `python:3.12-slim` con compiladores (`gcc`) y `libgomp1` (requerido por `scikit-learn` / OpenMP).
* Instala las dependencias de `requirements.txt` (`fastapi`, `uvicorn`, `scikit-learn`, `joblib`, `pandas`, `numpy`, `sqlalchemy`, `pymysql`, `imbalanced-learn`, etc.).
* Ignora `venv/`, `__pycache__/` y `.env` locales mediante `.dockerignore` para mantener la imagen limpia y liviana.
* Expone el microservicio ASGI en el puerto interno `8000` (`uvicorn main:app --host 0.0.0.0 --port 8000`).

### 3.2 Frontend ([frontend/Dockerfile](file:///e:/INNOVACION/GuardianPayV1/frontend/Dockerfile), [frontend/nginx.conf](file:///e:/INNOVACION/GuardianPayV1/frontend/nginx.conf) y [frontend/.dockerignore](file:///e:/INNOVACION/GuardianPayV1/frontend/.dockerignore))
* **Compilación Multi-Stage:**
  * *Etapa 1 (`node:20-alpine`):* Ejecuta `npm ci` y `npm run build` con `VITE_API_URL=""` (ruta relativa vacía). Esto evita direcciones hardcodeadas a `localhost:8000`, elimina problemas de CORS y previene bloqueos por *Mixed Content* en HTTPS.
  * *Etapa 2 (`nginx:1.27-alpine`):* Sirve únicamente los archivos estáticos compilados (`/usr/share/nginx/html`) con compresión `gzip`.
* **Reverse Proxy interno en Nginx (`nginx.conf`):**
  * `/api/`, `/health`, `/docs`, `/openapi.json` → Redirigen internamente a `http://backend:8000` preservando los encabezados `X-Real-IP`, `X-Forwarded-For` y `X-Forwarded-Proto` (indispensable para que FastAPI capture la IP pública real del cliente).
  * `/` → `try_files $uri $uri/ /index.html;` para enrutamiento SPA de React.

### 3.3 Orquestación Base y Producción ([docker-compose.yml](file:///e:/INNOVACION/GuardianPayV1/docker-compose.yml), [docker-compose.azure.yml](file:///e:/INNOVACION/GuardianPayV1/docker-compose.azure.yml) y [Caddyfile](file:///e:/INNOVACION/GuardianPayV1/Caddyfile))
* **`db` (`guardianpay_mysql` - `mysql:8.0`):**
  * Carga automáticamente [backend/backup/guardianpay_backup.sql](file:///e:/INNOVACION/GuardianPayV1/backend/backup/guardianpay_backup.sql) al inicializar el volumen por primera vez.
  * Persiste todos los datos en el volumen nombrado `guardianpay_mysql_data` (los usuarios, saldos, transferencias y vectores biométricos no se pierden al reiniciar o reconstruir contenedores).
  * Incluye `healthcheck` (`mysqladmin ping`) para que `backend` espere hasta que MySQL esté `healthy` antes de arrancar.
  * Mapea el puerto `3312:3306` en el host para evitar conflictos con instancias locales (`3306`, `3307`) u otros proyectos Docker (`3308–3311`).
* **`backend` (`guardianpay_backend`):** Se conecta por red interna Docker mediante `DB_HOST=db` y `DB_PORT=3306`, ejecutando `init_db.py` al inicio para verificar y agregar automáticamente columnas nuevas (`intentos_fallidos_biometria`, `cuenta_bloqueada`, `latitude`, `longitude`, `ip_address`).
* **`frontend` (`guardianpay_frontend`):** En entorno local mapea `3002:80` para pruebas locales sin colisiones (`http://localhost:3002`).
* **`caddy` (`guardianpay_caddy` - solo en `docker-compose.azure.yml`):** Escucha puertos `80` y `443` en Azure, gestiona el certificado TLS gratuito de Let's Encrypt para `{$DOMAIN}` (`guardianpay-g3.duckdns.org`) y reenvía el tráfico hacia `frontend:80` preservando `X-Forwarded-For`.

---

## 4. Proceso Paso a Paso que se Ejecutó para el Despliegue

1. **Configuración de Subdominio DNS (DuckDNS):**
   * Se registró el subdominio `guardianpay-g3.duckdns.org` apuntando a la IP pública `158.23.21.237`.
   * Se validó la propagación DNS (`nslookup guardianpay-g3.duckdns.org 8.8.8.8` → `158.23.21.237`).
2. **Aprovisionamiento de la VM en Azure:**
   * Creación de `vm-guardianpay` en `rg-guardianpay-prod` (`Mexico Central`, `Standard_B2as_v2`, `Ubuntu 24.04 LTS`, disco `StandardSSD_LRS`) con puertos `22`, `80` y `443` abiertos.
3. **Instalación de Docker y Despliegue vía SSH:**
   * Conexión remota por SSH (`ssh azureuser@158.23.21.237`) e instalación oficial de Docker Engine y Docker Compose Plugin (`https://get.docker.com`).
   * Clonado del repositorio desde GitHub en la rama `feature/incremento-3-geo-biometria`:
     ```bash
     git clone -b feature/incremento-3-geo-biometria https://github.com/SantiagoMendizabal/GuardianPayV1.git
     cd GuardianPayV1
     sudo DOMAIN=guardianpay-g3.duckdns.org docker compose -f docker-compose.yml -f docker-compose.azure.yml up -d --build
     ```
4. **Política de Resiliencia y Mantenimiento:**
   * Todos los contenedores usan `restart: unless-stopped`: si la VM de Azure se detiene para ahorrar saldo y luego se vuelve a encender, el stack completo arranca de forma autónoma sin intervención manual.
   * **Actualización ante nuevos cambios en GitHub:**
     ```bash
     cd ~/GuardianPayV1
     git pull
     sudo DOMAIN=guardianpay-g3.duckdns.org docker compose -f docker-compose.yml -f docker-compose.azure.yml up -d --build
     ```

---

## 5. Pruebas de Verificación en Producción (Resultados Reales)

Tras el despliegue en Azure se verificaron en vivo los servicios públicos bajo HTTPS:

| Prueba Ejecutada | Resultado Observado | Evidencia / Significado |
| :--- | :---: | :--- |
| `GET https://guardianpay-g3.duckdns.org/` | **`HTTP 200 OK`** | SPA React servida bajo certificado SSL Let's Encrypt válido (habilita cámara MediaPipe en smartphones). |
| `GET https://guardianpay-g3.duckdns.org/health` | **`HTTP 200 OK`** | `"database": "connected"`, `"total_users": 11`, `"total_transactions": 60`, `"model_version": "3.0.0"`, `"roc_auc_score": 0.948`. |
| `GET https://guardianpay-g3.duckdns.org/api/v1/geo/current` | **`HTTP 200 OK`** | Captura real de IP pública del cliente vía `X-Forwarded-For` (`Caddy → Nginx → FastAPI`) resolviendo geolocalización real. |
| `GET https://guardianpay-g3.duckdns.org/api/v1/dashboard/stats` | **`HTTP 200 OK`** | Consulta activa sobre `auditoria_ia` (`68` evaluaciones auditadas al momento del despliegue). |

---

## 6. Conexión desde MySQL Workbench (Local y Azure)

* **En entorno local (Docker Desktop en PC):**
  * **Hostname:** `127.0.0.1` · **Puerto:** `3312` · **Usuario:** `root` · **Contraseña:** `GuardianPayRoot2026!` · **Schema:** `guardianpay_db`
* **En Azure Nube (`vm-guardianpay`):**
  * *(Requiere habilitar regla de entrada TCP `3312` en el NSG de `vm-guardianpay` en Azure Portal → Redes)*.
  * **Hostname:** `158.23.21.237` · **Puerto:** `3312` · **Usuario:** `root` · **Contraseña:** `GuardianPayRoot2026!` · **Schema:** `guardianpay_db`

---

## 📝 7. TEXTOS LISTOS PARA COPIAR Y PEGAR

### A. Para el Informe Técnico (Capítulo de Arquitectura / Despliegue en Producción)

> **Despliegue en la Nube e Infraestructura Contenedorizada (Microsoft Azure + Docker + HTTPS)**
>
> Con el objetivo de garantizar la accesibilidad multiplataforma (escritorio y dispositivos móviles reales) y habilitar las APIs web seguras requeridas para la captura biométrica mediante cámara (`WebRTC` / `getUserMedia`), el sistema **GuardianPay** fue empaquetado mediante contenedores **Docker** y desplegado en **Microsoft Azure**.
>
> Se aprovisionó una máquina virtual dedicada (`vm-guardianpay`, grupo de recursos `rg-guardianpay-prod`) en la región `Mexico Central`, utilizando una instancia `Standard_B2as_v2` (2 vCPUs, 8 GiB de RAM, disco `StandardSSD_LRS` de 30 GiB) bajo el sistema operativo `Ubuntu Server 24.04 LTS`.
>
> La solución se orquestó mediante `Docker Compose` integrando cuatro servicios aislados en una red privada interna:
> 1. **`guardianpay_mysql` (`mysql:8.0`):** Base de datos relacional InnoDB inicializada automáticamente desde el respaldo oficial y respaldada por un volumen persistente (`guardianpay_mysql_data`) y verificación de salud (`healthcheck`).
> 2. **`guardianpay_backend` (`python:3.12-slim` + FastAPI):** Microservicio de inferencia antifraude que carga en memoria el clasificador `Random Forest` (`v3.0.0`, `ROC-AUC = 0.948`), ejecuta las migraciones automáticas de esquema y expone los endpoints REST en el puerto interno `8000`.
> 3. **`guardianpay_frontend` (Multi-stage `node:20-alpine` → `nginx:1.27-alpine`):** Compilación optimizada del cliente React + Vite utilizando rutas relativas (`VITE_API_URL=""`) y proxy inverso interno en Nginx hacia el backend para eliminar errores de CORS y preservar la dirección IP real del cliente (`X-Forwarded-For`).
> 4. **`guardianpay_caddy` (`caddy:2-alpine`):** Proxy inverso perimetral en los puertos `80` y `443`, vinculado al subdominio `guardianpay-g3.duckdns.org` (`158.23.21.237`), encargado de emitir y renovar automáticamente el certificado SSL/TLS mediante **Let's Encrypt**.
>
> La validación en producción (`https://guardianpay-g3.duckdns.org`) confirmó conectividad estable (`HTTP 200`), persistencia en MySQL, inferencia del modelo ML v3.0.0 y activación de la biometría facial 3D desde dispositivos móviles bajo protocolo seguro `HTTPS`.

---

### B. Para el Manual de Usuario v2.0 (Sección de Acceso Web / Despliegue en Nube)

> **1.X. ACCESO EN LA NUBE Y EJECUCIÓN EN CONTENEDORES (PRODUCCIÓN AZURE)**
>
> Además de la ejecución local mediante scripts `.bat`, **GuardianPay** cuenta con un entorno productivo desplegado en **Microsoft Azure** mediante **Docker**, accesible desde cualquier navegador web de PC o teléfono celular sin necesidad de instalaciones locales.
>
> * **Enlace oficial de acceso (HTTPS):** `https://guardianpay-g3.duckdns.org`
> * **Documentación interactiva Swagger UI:** `https://guardianpay-g3.duckdns.org/docs`
>
> **Requisitos para uso desde celular:**
> * Acceder siempre usando el prefijo seguro **`https://`** para que el navegador móvil autorice el uso de la cámara frontal (requerida en la verificación Biométrica Facial 3D con MediaPipe) y la geolocalización.
>
> **Ejecución mediante Docker en entorno local (para desarrolladores):**
> Para levantar toda la plataforma (Base de Datos MySQL 8.0, Backend FastAPI y Frontend Nginx) con un solo comando sin colisionar con otros servicios locales:
> ```bash
> docker compose up -d --build
> ```
> * **Aplicación Web Local:** `http://localhost:3002`
> * **API Swagger Local:** `http://localhost:8001/docs`
> * **Conexión MySQL Workbench (Docker Local):** Host `127.0.0.1`, Puerto `3312`, Usuario `root`, Base de datos `guardianpay_db`.
>
> **Actualización en el servidor Azure (`vm-guardianpay`):**
> Para aplicar nuevas versiones publicadas en el repositorio manteniendo intactos los datos almacenados en MySQL:
> ```bash
> ssh azureuser@158.23.21.237
> cd ~/GuardianPayV1 && git pull
> sudo DOMAIN=guardianpay-g3.duckdns.org docker compose -f docker-compose.yml -f docker-compose.azure.yml up -d --build
> ```

# 🚀 GuardianPay — Guía Completa de los 3 Incrementos para PPT y Exposición en Clase

**Proyecto:** GuardianPay – Billetera Digital Segura con Detección de Fraude en Tiempo Real (IA + Biometría 3D + GeoIP + SOC)  
**Rama Unificada Final:** `unificacion`  
**Stack Principal:** React 18 + Vite + Tailwind CSS + Leaflet | FastAPI (Python 3.12) + Scikit-Learn | MySQL 8.0 | Docker Compose + Nginx + Caddy HTTPS (Azure VM)

---

## 🎯 Cómo usar este documento para tu PPT

Cada sección está diseñada para que puedas **copiar directo a diapositivas** (con bloques cortos *"Para poner en la lámina"* y un bloque *"Qué explicar oralmente en clase"*), pero incluye **toda la arquitectura, fórmulas, endpoints, tablas de BD, métricas y casos de prueba** para que respondas cualquier pregunta técnica del docente o jurado.

---

## 📌 Vista Panorámica del Proyecto (Diapositiva Introductoria)

### ¿Qué problema resuelve GuardianPay?
Las billeteras digitales tradicionales validan únicamente credenciales estáticas (PIN/contraseña) y realizan controles tardíos. Si un atacante roba el celular, intercepta credenciales o usa una VPN, puede vaciar la cuenta en segundos.

### ¿Qué aporta GuardianPay? (Defensa en Profundidad en 4 Capas)
1. **Capa 1 — Motor Predictivo ML en tiempo real (`< 60 ms`):** `GuardianPay-RandomForest v3.0.0` (`120` árboles, balanceo `SMOTE`, `ROC-AUC = 0.948`, `Recall de Fraude = 93.3%`).
2. **Capa 2 — Inteligencia Geográfica y Cinemática (Incremento 3):** Detección real de IP (`X-Forwarded-For`), cálculo geodésico con **Haversine** (`Viaje Imposible > 120 km/h` y `>= 20 km`) y **Mapa Interactivo Leaflet**.
3. **Capa 3 — Verificación Biométrica 3D + Respuesta Activa (Core + Incremento 2):** Reto Step-Up con **Google MediaPipe FaceMesh** (`468` landmarks → vector `128D` normalizado L2, similitud del coseno `>= 85%`), bloqueo al 3er fallo, alertas **Gmail SMTP** y **Magic Link HMAC-SHA256** (*"No fui yo — Congelar Cuenta 24h"*).
4. **Capa 4 — Auditoría SOC y Despliegue Cloud (Incrementos 1 y 2):** Panel SOC dinámico conectado a MySQL (`auditoria_ia`) y arquitectura contenerizada **Docker + HTTPS** lista para PC local y **Microsoft Azure VM**.

---

# 🐳 INCREMENTO 1: Contenedorización Docker, Proxy Inverso HTTPS y Despliegue en Azure

> **Objetivo del Incremento 1:** Sacar GuardianPay del entorno local (*"en mi PC sí funciona"*) y llevarlo a una infraestructura reproducible con **Docker Compose** y **HTTPS automático**, indispensable para que la **Cámara 3D** y el **GPS HTML5** funcionen desde cualquier navegador móvil o laptop en Internet.

## 1.1 Problema Técnico que Resuelve
* Los navegadores modernos (`Chrome`, `Safari`, `Edge`) **bloquean por seguridad** el acceso a `navigator.mediaDevices.getUserMedia` (cámara web para biometría 3D) y `navigator.geolocation` (GPS) si el sitio se abre por `http://IP-PUBLICA` sin certificado SSL. Solo los permiten en `localhost` o bajo **`https://`** con certificado válido.
* Además, ejecutar Python, MySQL y Node manualmente en un servidor nuevo suele generar incompatibilidades de versiones, puertos y variables de entorno.

## 1.2 Arquitectura de Contenedores Implementada

### En Entorno Local (Docker Desktop — 3 contenedores)
* **`guardianpay_mysql` (`mysql:8.0`):** Puerto `3312:3306`, base `guardianpay_db`, carga inicial automática de `backend/backup/guardianpay_backup.sql`, volumen persistente `guardianpay_mysql_data`, charset `utf8mb4_unicode_ci` y `healthcheck` cada `5s`.
* **`guardianpay_backend` (`python:3.12-slim`):** Puerto `8001:8000` (en local), compila dependencias con `gcc` y `libgomp1` (necesario para OpenMP de `scikit-learn`), ejecuta `uvicorn main:app --host 0.0.0.0 --port 8000`.
* **`guardianpay_frontend` (Multi-stage `node:20-alpine` → `nginx:1.27-alpine`):** Puerto `3002:80`. Compila React con `VITE_API_URL=""` (ruta relativa) y Nginx sirve el SPA compilado + hace proxy inverso interno hacia `http://backend:8000`.

### En Producción Nube (Microsoft Azure VM — 4 contenedores)
* Se añade **`guardianpay_caddy` (`caddy:2-alpine`)** mediante `docker-compose.azure.yml` + `Caddyfile`:
  * Escucha los puertos `80` y `443`.
  * Obtiene y renueva **automáticamente certificados SSL/TLS gratuitos de Let's Encrypt** usando el subdominio **`https://guardianpay-g3.duckdns.org`**.
  * Reenvía las cabeceras de red **`X-Real-IP`**, **`X-Forwarded-For`** y **`X-Forwarded-Proto`** hacia Nginx → FastAPI, evitando que el backend vea solo la IP privada del puente Docker (`172.x.x.x`).

```text
[Celular / Laptop Usuario]
         │  HTTPS (443 · SSL Let's Encrypt)
         ▼
https://guardianpay-g3.duckdns.org (DuckDNS → IP Pública Azure 158.23.21.237)
         │
         ▼
┌────────────────────────────────────────────────────────────────┐
│   VM AZURE: vm-guardianpay (Ubuntu 24.04 LTS · B2as_v2)        │
│                                                                │
│   [Caddy :80/:443] ──► [Frontend Nginx :80]                    │
│                           ├── "/"              ──► React SPA   │
│                           └── "/api", "/health"──► [FastAPI]   │
│                                                       │        │
│                                                       ▼        │
│                                              [MySQL 8.0 :3306] │
└────────────────────────────────────────────────────────────────┘
```

## 1.3 Especificaciones de Infraestructura Cloud y Red
* **Suscripción / Grupo:** `Azure for Students` | Grupo de recursos `rg-guardianpay-prod` | Región `Mexico Central`.
* **Máquina Virtual (`vm-guardianpay`):** SKU `Standard_B2as_v2` (**2 vCPUs**, **8 GiB RAM**, disco `StandardSSD_LRS` de `30 GiB`), SO `Ubuntu Server 24.04 LTS` (`x64 Gen2`).
* **Red / NSG:** IP Pública `158.23.21.237` (IP privada `172.16.0.4`). Puertos habilitados en NSG: `22` (SSH), `80` (validación Let's Encrypt + redirect), `443` (HTTPS), `3312` (opcional MySQL Workbench remoto).
* **Ventaja de `VITE_API_URL=""` + Nginx Proxy:** El navegador siempre habla al mismo origen (`https://guardianpay-g3.duckdns.org` o `http://localhost:3002`), eliminando errores de **CORS** y **Mixed Content**.

## 1.4 Archivos Clave del Incremento 1
* [docker-compose.yml](file:///e:/INNOVACION/GuardianPayV1/docker-compose.yml) — Orquestación base de `db`, `backend` y `frontend` + paso de variables SMTP/Secret/URL.
* [docker-compose.azure.yml](file:///e:/INNOVACION/GuardianPayV1/docker-compose.azure.yml) — Extensión productiva con servicio `caddy` (`80:80`, `443:443`).
* [Caddyfile](file:///e:/INNOVACION/GuardianPayV1/Caddyfile) — Reverse proxy TLS automático con preservación de IP real.
* [backend/Dockerfile](file:///e:/INNOVACION/GuardianPayV1/backend/Dockerfile) y [backend/.dockerignore](file:///e:/INNOVACION/GuardianPayV1/backend/.dockerignore).
* [frontend/Dockerfile](file:///e:/INNOVACION/GuardianPayV1/frontend/Dockerfile), [frontend/nginx.conf](file:///e:/INNOVACION/GuardianPayV1/frontend/nginx.conf) y [frontend/.dockerignore](file:///e:/INNOVACION/GuardianPayV1/frontend/.dockerignore).

## 1.5 Puntos Clave para tu Lámina PPT (Incremento 1)
* **Título sugerido:** *Incremento 1: Arquitectura Contenerizada y Despliegue Seguro HTTPS en Azure*
* **Bullets cortos para lámina:**
  * Orquestación con **Docker Compose** (MySQL 8.0 + FastAPI + Nginx React Multi-stage).
  * **Caddy + DuckDNS + Let's Encrypt:** HTTPS automático para habilitar WebCam (MediaPipe 3D) y GPS en celulares.
  * **Proxy Reverso (`nginx.conf`):** Mismo origen sin problemas de CORS/Mixed Content y reenvío de IP real (`X-Forwarded-For`).
  * **Persistencia garantizada:** Volumen Docker `guardianpay_mysql_data` + auto-migración de esquema al arrancar (`init_db.py`).
* **Qué decir al exponer:** *"En el Incremento 1 empaquetamos toda la aplicación en contenedores reproducibles. Un reto crítico era que los celulares bloquean la cámara 3D y el GPS si no hay HTTPS; por eso integramos Caddy con certificado automático Let's Encrypt sobre Azure VM (`Standard_B2as_v2`), pasando además las cabeceras de IP real para que los siguientes módulos de geolocalización funcionen exactamente igual en la nube y en local."*

---

# 📧 INCREMENTO 2: Notificaciones Gmail, Magic Link Criptográfico y Dashboard SOC Dinámico

> **Objetivo del Incremento 2:** Convertir la detección de fraude en **respuesta activa hacia el usuario** mediante correos en segundo plano con enlace de emergencia firmado (`HMAC-SHA256`), y eliminar datos estáticos del **Dashboard de Auditoría IA** para reflejar el comportamiento real del modelo `v3.0.0` y MySQL.

## 2.1 Sistema de Correos Transaccionales y de Seguridad (`mailer.py`)
El backend usa **FastAPI `BackgroundTasks`** para enviar correos vía **Gmail SMTP (`smtp.gmail.com:587` con `STARTTLS`)** de manera asíncrona, de modo que el tiempo de respuesta de `POST /api/v1/transfer` se mantenga bajo (`< 60 ms`) sin esperar al servidor de correo.

### Las 3 Plantillas HTML Automatizadas
1. **Correo 1 — Comprobante Digital (`send_transfer_receipt`):**
   * Se dispara automáticamente cuando una transferencia legítima se completa en MySQL.
   * Incluye monto en soles, nombre del destinatario, código de operación (`OP-XXXXXXXX`) y hora.
2. **Correo 2 — Alerta Urgente + Magic Link (`send_fraud_alert_email`):**
   * Se dispara en **dos escenarios críticos**:
     1. Cuando el motor IA intercepta la transferencia (`score >= 70%`, decisión `DESAFIO_BIOMETRICO`).
     2. Cuando un atacante/usuario falla **3 intentos biométricos consecutivos** (`verificaBiometriaAPI`).
   * Detalla monto, hora, ubicación y las **razones anómalas exactas** detectadas por el modelo.
   * Contiene el botón rojo de emergencia:
     **`🚨 NO FUI YO — CONGELAR MI CUENTA AHORA`**
     apuntando a `{PUBLIC_BASE_URL}/api/v1/auth/emergency-freeze?token=<TOKEN_HMAC>`.
3. **Correo 3 — Confirmación de Bloqueo (`send_freeze_confirmation_email`):**
   * Se envía inmediatamente después de que el usuario hace clic en el Magic Link, confirmando que su línea quedó congelada preventivamente por **24 horas**.

## 2.2 Seguridad Criptográfica del Magic Link (`HMAC-SHA256`)
Para evitar que alguien adivine la URL o congele la cuenta de otro usuario cambiando el número en la URL:
1. **Generación (`generate_freeze_token`):**
   * Construye el payload `"{phone}:{expires_at}"` con **expiración estricta de 30 minutos**.
   * Firma con `hmac.new(SECRET_KEY, data, hashlib.sha256).hexdigest()` → token final `phone:expires_at:signature`.
2. **Verificación (`verify_freeze_token`) en `GET /api/v1/auth/emergency-freeze`:**
   * Valida formato de 3 partes.
   * Verifica que el tiempo actual no supere `expires_at` (si expiró → HTTP `403`).
   * Recalcula la firma y compara en **tiempo constante** con `hmac.compare_digest(...)` (si fue alterado → HTTP `403`).
3. **Efecto en Base de Datos y Auditoría:**
   * Actualiza en MySQL tabla `usuarios`: `cuenta_bloqueada = True` y `bloqueada_hasta = now + 24 horas`.
   * Registra evento en tabla `auditoria_ia` con código `FREEZE-<timestamp>` y `decision_ia = "CONGELAMIENTO_POR_EMAIL"`, `score_obtenido = 100.0`, `nivel_riesgo = "CRÍTICO"`.
   * Responde una página HTML limpia de confirmación (`GuardianPay SOC`).

## 2.3 Correcciones del Dashboard SOC (`DashboardAuditoria.jsx` + `main.py` + `aiFraudEngine.js`)
Antes de este incremento, varias métricas del panel estaban escritas a mano o contenían bugs sutiles de conteo. Se corrigió integralmente:
1. **Metadatos dinámicos del modelo ML:** `GET /api/v1/dashboard/stats` ahora lee y devuelve `"modelo": metadata` directo desde `backend/model/model_metadata.json` (`GuardianPay-RandomForest v3.0.0`, `120` árboles, `ROC-AUC >= 0.948`, `Recall 93.3%`, `SMOTE 50% - 50%`), eliminando valores viejos hardcodeados.
2. **Conteo exacto de fraudes reales:** Anteriormente el filtro de `bloqueados` contaba cualquier registro con `score >= 70` incluso si luego había sido aprobado legítimamente por biometría facial. Ahora excluye `APROBADO_BIOMETRIA` y contabiliza con precisión `DESAFIO_BIOMETRICO`, `TRANSACCION_BLOQUEADA_BIOMETRIA` y `CONGELAMIENTO_POR_EMAIL`.
3. **Evaluación dinámica de "Monto Elevado":** Además de `monto > 200`, calcula `esMontoElevado` comparando contra el promedio histórico de cada usuario (`monto >= user_avg * 1.8` con `monto > 50`).
4. **Registro real del monto en fallos biométricos:** `VerifyBiometricsRequest` recibe `monto` desde [BiometricModal.jsx](file:///e:/INNOVACION/GuardianPayV1/frontend/src/components/BiometricModal.jsx) (prop `pendingTx`), guardando el monto real intentado en `BLOQ-BIO-...` en lugar de `S/ 0.00`.
5. **Bugs de UI y conexión corregidos:**
   * Uso de operador nullish `??` para latencias de `0.0 ms` (antes `|| 18` ocultaba inferencias ultrarrápidas).
   * Conteo dinámico del badge de registros (`ultimasAuditorias.length`).
   * Timeout ampliado a `8000 ms` en `obtenerEstadisticasDashboardAPI()` y eliminación del fallback silencioso con datos falsos (`data: null` para mostrar estado real de conexión).
   * Enmascaramiento PCI-DSS/SOC de nombres, teléfonos y códigos en la tabla en vivo (`maskUserName`, `maskPhone`, `maskOperationCode`).

## 2.4 Archivos Clave del Incremento 2
* [backend/services/mailer.py](file:///e:/INNOVACION/GuardianPayV1/backend/services/mailer.py) — Tokens HMAC-SHA256, cliente SMTP STARTTLS y las 3 plantillas HTML.
* [backend/main.py](file:///e:/INNOVACION/GuardianPayV1/backend/main.py) — `BackgroundTasks` en `/api/v1/transfer` y `/api/v1/biometria/verificar`, endpoint `/api/v1/auth/emergency-freeze` y `/api/v1/dashboard/stats`.
* [frontend/src/components/DashboardAuditoria.jsx](file:///e:/INNOVACION/GuardianPayV1/frontend/src/components/DashboardAuditoria.jsx) — Panel SOC dinámico conectado a MySQL/FastAPI.
* [frontend/src/components/BiometricModal.jsx](file:///e:/INNOVACION/GuardianPayV1/frontend/src/components/BiometricModal.jsx) y [frontend/src/services/aiFraudEngine.js](file:///e:/INNOVACION/GuardianPayV1/frontend/src/services/aiFraudEngine.js).

## 2.5 Puntos Clave para tu Lámina PPT (Incremento 2)
* **Título sugerido:** *Incremento 2: Respuesta Activa por Gmail (Magic Link HMAC) y Dashboard SOC Real*
* **Bullets cortos para lámina:**
  * **3 Correos asíncronos (`BackgroundTasks`):** Comprobante exitoso, Alerta urgente con botón rojo y Confirmación de bloqueo (sin frenar la API).
  * **Magic Link Seguro (`HMAC-SHA256`):** Expiración de `30 min` y validación en tiempo constante; con 1 clic desde el celular congela la cuenta `24h`.
  * **Dashboard SOC 100% dinámico:** Métricas reales de `model_metadata.json` (`v3.0.0`, `0.948 ROC-AUC`, `93.3% Recall`), filtrado real de `APROBADO_BIOMETRIA` y enmascaramiento de privacidad.
* **Qué decir al exponer:** *"En el Incremento 2 conectamos el motor de IA con el usuario real mediante correo Gmail asíncrono. Si un atacante intenta una operación sospechosa o falla 3 veces la biometría facial, el titular recibe una alerta con un enlace firmado criptográficamente con HMAC-SHA256 válido por 30 minutos; con un toque desde su celular congela su cuenta 24 horas y todo queda auditado en el Dashboard SOC sin datos simulados."*

---

# 🌍 INCREMENTO 3: IP Real, Geolocalización GeoIP, Fórmula Haversine y Mapa de Viaje Imposible

> **Objetivo del Incremento 3:** Reemplazar ubicaciones estáticas de texto por **telemetría IP/GPS real**, cálculo matemático exacto de distancia y velocidad sobre la curvatura terrestre (**Fórmula de Haversine**) y visualización táctica en un **mapa interactivo Leaflet** cuando ocurre un *Viaje Imposible*.

## 3.1 Detección Real de IP y Resolución GeoIP (`geo_service.py`)
1. **Extracción de IP Real (`extract_client_ip`):**
   * Respeta el orden de proxies inversos: `X-Forwarded-For` (primer IP cliente) → `X-Real-IP` → `request.client.host`.
   * `_is_private_ip` usa el módulo estándar `ipaddress` de Python para identificar IPs locales, loopback y subredes internas de Docker (`172.16.x.x – 172.31.x.x`), asignando coordenadas base seguras (`Arequipa: -16.409047, -71.537451`) sin desperdiciar llamadas externas.
2. **Resolución GeoIP Resiliente (`resolve_ip_geolocation`):**
   * Consulta principal en servidor Python a `ip-api.com` (evita *Mixed Content* en HTTPS) y fallback secundario a `ipwho.is`.
   * **Protección de latencia:** `timeout = 0.8s` + **caché en memoria thread-safe** (`_GEO_CACHE` con `threading.Lock` y TTL de `3600s` = 1 hora). Si ambas APIs fallan, cae elegantemente a `DEFAULT_BASE_GEO` sin detener la transferencia.
   * Endpoint dedicado: `GET /api/v1/geo/current` consultado al abrir la pantalla de transferencia.

## 3.2 Matemática Geodésica: Fórmula de Haversine y Regla de Velocidad
Al ejecutar una transferencia, el backend compara la última transacción `COMPLETADO` del emisor en MySQL (`latitude`, `longitude`, `created_at` almacenados en tabla `transferencias`) contra la posición actual:

1. **Cálculo de distancia geodésica (`haversine_distance_km`):**
   $$d = 2R \cdot \arcsin\left(\sqrt{\sin^2\left(\frac{\Delta\phi}{2}\right) + \cos(\phi_1)\cos(\phi_2)\sin^2\left(\frac{\Delta\lambda}{2}\right)}\right)$$
   Donde $(\phi_1, \lambda_1)$ es la coordenada anterior, $(\phi_2, \lambda_2)$ es la actual y $R$ el radio terrestre en km.
2. **Cálculo de velocidad implícita (`evaluate_impossible_travel`):**
   $$\text{velocidad (km/h)} = \frac{\text{distancia\_km}}{\max(\Delta t_{\text{horas}},\; 1/3600)}$$
3. **Criterio de Viaje Imposible + Mitigación de Falsos Positivos:**
   * **Regla base:** `distancia_km >= 20.0 km` **Y** `velocidad_kmh > 120.0 km/h`.
   * **Mitigación de IPs móviles de Perú (Claro/Movistar/Entel/Bitel):** Muchas operadoras móviles asignan IPs geolocalizadas a otra zona sin precisión exacta. Si `is_gps == False` y `distancia_km < 50.0 km`, **NO bloquea ciegamente**: registra la variación como telemetría sin provocar falso positivo. En cambio, con **GPS satelital (`is_gps = True`)** o saltos mayores (`>= 50 km`, ej. Lima `~1,010 km` o Miami VPN `~4,500 km`), activa `impossible_travel = True` y eleva el score de riesgo a crítico (`>= 88.5`).

## 3.3 Selector Híbrido, Eliminación de Race Condition y Mapa Interactivo (`Leaflet`)
1. **Selector Híbrido en [TransferScreen.jsx](file:///e:/INNOVACION/GuardianPayV1/frontend/src/components/TransferScreen.jsx):**
   * Usa por defecto la **ubicación real por IP** (`GET /api/v1/geo/current`) y permite solicitar **GPS real HTML5** (`navigator.geolocation` con `enableHighAccuracy: true`).
   * Incluye nodos simuladores para demostrar ataques en vivo al jurado: **La Joya (`-16.588056, -71.825833`)**, **Lima (`+1,010 km`)** y **Miami VPN (`+4,500 km`)** (usando `simulated_delta_minutes = 1` en modo demo para evidenciar al instante un salto de `> 2,100 km/h` aunque la última transacción real haya sido hace horas o días).
2. **Mapa Interactivo (`ImpossibleTravelMap.jsx` + `FraudAlertScreen.jsx`):**
   * Construido con `leaflet` (`1.9.4`) y `react-leaflet` (`4.2.1`), auto-encuadrado dinámico (`AutoFitBounds`).
   * Dibuja **Pin A (verde)** en la última ubicación legítima, **Pin B (rojo pulsante)** en la ubicación sospechosa actual, una **polilínea roja punteada** conectándolos y tarjetas métricas con **Distancia Haversine (km)** y **Velocidad Calculada (km/h)**.
   * Utiliza tiles de OpenStreetMap estilizados en modo oscuro (`invert` + `hue-rotate-180`), libres de marcas de agua o claves API externas.
3. **Corrección de Estabilidad Frontend (`EvaluatingOverlay.jsx` & `App.jsx`):**
   * Se corrigió la *race condition* donde el radar de evaluación cerraba por temporizador fijo antes de recibir la respuesta del backend; ahora espera la respuesta real de `ejecutarTransferenciaAPI` antes de navegar a `FRAUD_ALERT` o `VOUCHER`.
   * Se estabilizó `onInputChange` con `useRef` eliminando el error `Maximum update depth exceeded`.

## 3.4 Archivos Clave del Incremento 3
* [backend/services/geo_service.py](file:///e:/INNOVACION/GuardianPayV1/backend/services/geo_service.py) — Extracción IP, GeoIP con caché/timeout `0.8s`, Haversine y `evaluate_impossible_travel`.
* [backend/models.py](file:///e:/INNOVACION/GuardianPayV1/backend/models.py) y [backend/init_db.py](file:///e:/INNOVACION/GuardianPayV1/backend/init_db.py) — Columnas `latitude`, `longitude`, `ip_address` en tabla `transferencias` con auto-migración `ALTER TABLE`.
* [frontend/src/components/ImpossibleTravelMap.jsx](file:///e:/INNOVACION/GuardianPayV1/frontend/src/components/ImpossibleTravelMap.jsx) y [frontend/src/components/FraudAlertScreen.jsx](file:///e:/INNOVACION/GuardianPayV1/frontend/src/components/FraudAlertScreen.jsx).
* [frontend/src/components/TransferScreen.jsx](file:///e:/INNOVACION/GuardianPayV1/frontend/src/components/TransferScreen.jsx), [frontend/src/components/EvaluatingOverlay.jsx](file:///e:/INNOVACION/GuardianPayV1/frontend/src/components/EvaluatingOverlay.jsx) y [frontend/src/App.jsx](file:///e:/INNOVACION/GuardianPayV1/frontend/src/App.jsx).

## 3.5 Puntos Clave para tu Lámina PPT (Incremento 3)
* **Título sugerido:** *Incremento 3: GeoIP Real, Cinemática Haversine y Mapa de Viaje Imposible*
* **Bullets cortos para lámina:**
  * **IP Real + GeoIP con Caché (`0.8s` timeout):** Lectura desde `X-Forwarded-For` detrás de Caddy/Nginx sin afectar la latencia del motor ML.
  * **Fórmula de Haversine:** Distancia geodésica real en km y velocidad implícita (`km/h`); alerta crítica cuando `dist >= 20 km` y `velocidad > 120 km/h`.
  * **Mitigación inteligente:** Tolerancia `< 50 km` si no hay GPS para evitar falsos positivos en operadoras móviles; rigor total con GPS o VPN internacional.
  * **Visualización táctica Leaflet:** Ruta animada Pin A → Pin B, distancia exacta y velocidad calculada dentro de `FraudAlertScreen`.
* **Qué decir al exponer:** *"En el Incremento 3 dotamos al sistema de conciencia geográfica real. El backend extrae la IP del cliente tras el proxy, consulta GeoIP con caché en memoria para no perder velocidad, y calcula con la fórmula esférica de Haversine si la distancia y el tiempo desde su última operación implican una velocidad físicamente imposible (> 120 km/h). Cuando ocurre —por ejemplo un salto de Arequipa a La Joya o a una VPN en Miami en 1 minuto— interceptamos el pago y mostramos al instante el mapa táctico Leaflet con la ruta y velocidad calculada."*

---

# 🧠 Sección de Soporte para Preguntas del Jurado (Motor Base Integrado)

Si durante la exposición el profesor pregunta cómo se une todo con la **Inteligencia Artificial**, la **Biometría 3D** y la **Base de Datos**, ten estos datos exactos listos:

## A. Modelo Random Forest + Reglas Situacionales (`backend/main.py` + `model_metadata.json`)
* **Modelo:** `GuardianPay-RandomForest v3.0.0` (`120` árboles, `max_depth=10`, `sklearn 1.9.1`).
* **Balanceo de datos:** `SMOTE (50% legítimo - 50% fraude, k_neighbors=5, solo en train)` → evita el sesgo hacia la clase mayoritaria sin contaminar test.
* **Métricas oficiales:**
  * **ROC-AUC:** `0.948`
  * **Recall de Fraude:** `93.3%` (`347` fraudes detectados de `372` en evaluación; `< 6.7%` falsos negativos).
  * **Accuracy:** `88.5%` | **Umbral de desafío biométrico (`threshold`):** `70%` (`0.7`).
* **7 Variables de entrada del modelo:** `monto`, `hora`, `es_madrugada` (`00:00–05:00`), `es_contacto_nuevo`, `es_ubicacion_inusual`, `saldo_previo`, `intentos_fallidos`.
* **Reglas situacionales en tiempo real sobre el score base:**
  * **Viaje Imposible (`impossible_travel`):** eleva score mínimo a `88.5%`.
  * **Velocity Attack (ráfaga en 15 min):** `>= 3` tx eleva a `>= 84.0%`; `2` tx previas suman `+28.0%`.
  * **Desviación de gasto habitual (`ratio_gasto`):** compara el monto contra el promedio histórico real del emisor en MySQL (`+12%`, `+20%` o `+35%`).

## B. Biometría Facial 3D Privada (`mediapipeFace.js` + `BiometricModal.jsx`)
* **Extracción geométrica (`468` landmarks de Google MediaPipe FaceMesh):**
  * Calcula rotación e inclinación facial (`roll`, `yaw`, `pitch`) para validar que el rostro esté centrado.
  * Toma `38` puntos anatómicos clave en 3D (`X, Y, Z` = `114` valores invariantes a escala y rotación alineados al eje ocular) + `14` ratios morfológicos antropométricos (altura facial, ancho pómulos, boca, nariz-mentón, profundidad Z) = **Vector único de `128` dimensiones con normalización L2**.
  * **Cumplimiento Ley 29733 (Protección de Datos):** Nunca se guardan fotografías ni video en MySQL, únicamente el vector matemático irreversible (`usuarios.embedding_facial`).
* **Cotejo y Escalado de Bloqueos:**
  * Compara en backend mediante **Similitud del Coseno** (`umbral >= 0.85`).
  * **Regla 1:** Al **3er intento biométrico fallido** en una operación → se bloquea la transacción (`TRANSACCION_BLOQUEADA_BIOMETRIA` con el `monto_evaluado` real) y se dispara **Correo 2** de alerta.
  * **Regla 2:** Al acumular **3 transacciones bloqueadas consecutivas** → la cuenta se **congela automáticamente 24 horas** (`cuenta_bloqueada = True`, `bloqueada_hasta`).

## C. Base de Datos Relacional MySQL (`4` Tablas en `guardianpay_db`)
1. **`usuarios`:** Datos de cuenta (`dni`, `phone`, `email`, `pin` con hash PBKDF2, `balance`), estado biométrico (`embedding_facial`, `biometria_activa`) y control de seguridad (`intentos_fallidos_biometria`, `bloqueos_transaccion_consecutivos`, `cuenta_bloqueada`, `bloqueada_hasta`).
2. **`transferencias`:** Historial atómico (`operation_code`, `sender_id`, `receiver_id`, `amount`, `location_str`, `latitude`, `longitude`, `ip_address`, `risk_score`, `risk_level`, `decision`, `status`, `created_at`).
3. **`auditoria_ia`:** Registro XAI de cada inferencia y evento SOC (`operation_code`, variables binarias, `score_obtenido`, `decision_ia` como `APROBADO`, `DESAFIO_BIOMETRICO`, `APROBADO_BIOMETRIA`, `TRANSACCION_BLOQUEADA_BIOMETRIA`, `CONGELAMIENTO_POR_EMAIL`, `tiempo_inferencia_ms`).
4. **`contactos_frecuentes`:** Red de confianza (`user_id`, `contact_user_id`, `contador_transferencias`, `es_favorito`).

---

## 🎬 Guion de Demo en Vivo Recomendado (3 Minutos para Lucirse en Clase)

1. **Paso 1 — Mostrar el Dashboard SOC (Incremento 2):** Ingresar con `987654321` / `123456`, abrir **Auditoría IA**, señalar el indicador verde **`MySQL & FastAPI Activo`** y la tarjeta dinámica **`v3.0.0` (`ROC-AUC 0.948`, `Recall 93.3%`, `SMOTE 50%-50%`)**.
2. **Paso 2 — Transferencia Normal + Comprobante Gmail (Incremento 1 + 2):** Ir a *Transferir*, elegir horario diurno `14:30`, ubicación real, enviar `S/ 25.00` a `981234567` (Lucía Gómez). Mostrar aprobación inmediata (`VoucherScreen`) y llegada de **Correo 1 (Comprobante)** a Gmail.
3. **Paso 3 — Ataque de Viaje Imposible + Mapa + Biometría 3D + Magic Link (Incremento 3 + Core + Incremento 2):**
   * En *Transferir*, activar en el simulador el nodo **`La Joya`** (o `Miami VPN`). Enviar operación → `EvaluatingOverlay` consulta backend y bloquea al instante.
   * Señalar en `FraudAlertScreen` el **Mapa Leaflet Haversine** (Pin A verde → Pin B rojo, distancia exacta en km y velocidad imposible `> 2,000 km/h`).
   * Abrir **Validar con Reconocimiento Facial** (cámara MediaPipe 3D funcionando gracias a HTTPS/localhost): mostrar cómo rechaza a un impostor o aprueba al titular.
   * Mostrar en Gmail la llegada de **Correo 2 (Alerta Urgente)**, presionar **`NO FUI YO — CONGELAR MI CUENTA AHORA`** desde el celular/navegador → ver confirmación HTML (`200 OK`) + **Correo 3**, y comprobar en Auditoría IA el evento **`CONGELAMIENTO_POR_EMAIL`**.

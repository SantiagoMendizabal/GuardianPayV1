# 🚀 GUÍA DE IMPLEMENTACIÓN · INCREMENTO FINAL GUARDIANPAY (AZURE + GMAIL + IP/MAPA + DASHBOARD)

**Rama de trabajo:** `unificacion`  
**Objetivo del Incremento Final:** Llevar **GuardianPay** a producción accesible desde cualquier celular mediante **Docker en Azure VM (Ubuntu + HTTPS)**, integrar notificaciones reales por **Gmail con congelamiento de emergencia (*Magic Link*)**, corregir las partes estáticas del **Dashboard de Auditoría IA** y evolucionar la detección de **IP / Viaje Imposible (Haversine + Mapa Interactivo)**.

---

## 👥 1. División de Trabajo del Equipo (Para evitar conflictos en Git)

Para que nadie pise el código del otro al hacer `git push`, cada integrante trabajará en archivos separados:

| Responsable | Incremento Asignado | Archivos Principales a Crear / Modificar |
| :--- | :--- | :--- |
| **Tú (Líder / DevOps)** | **Incremento 1:** Dockerización, Nginx/Caddy HTTPS y despliegue en VM Azure (`vm-sumaq-spa`) | `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `docker-compose.yml`, `Caddyfile`, `.env.docker.example` |
| **Santiago Mendizábal** | **Incremento 2:** Correos Gmail + *Magic Link* ("No fui yo — Congelar Cuenta") + Corrección de datos estáticos en Dashboard | `backend/services/mailer.py`, endpoints en `backend/main.py`, `frontend/src/components/DashboardAuditoria.jsx`, `frontend/src/services/aiFraudEngine.js` |
| **Jonathan Amanca** | **Incremento 3:** Detección real de IP (`X-Forwarded-For`), fórmula matemática **Haversine** y **Mapa Interactivo (Leaflet)** en alertas | `backend/services/geo_service.py`, `backend/models.py` (lat/lng opcional en tx), `frontend/src/components/ImpossibleTravelMap.jsx`, `FraudAlertScreen.jsx`, `TransferScreen.jsx` |

> **Regla de oro para Git:** Santiago crea `backend/services/mailer.py` y Jonathan crea `backend/services/geo_service.py`. Así ambos casi no chocan en `backend/main.py` y solo conectan llamadas de 3–5 líneas.

---

## 🐳 2. INCREMENTO 1 · Despliegue Completo en Azure VM con Docker (Tú)

### 2.1 Diagnóstico real de tu Máquina Virtual en Azure
Según tu configuración actual en Azure (`vm-sumaq-spa`, grupo `rg-sumaq-prod`):
* **Suscripción:** *Azure for Students* (bono de $100).
* **Tamaño (`Standard_B2as_v2`):** **2 vCPUs y 8 GiB de RAM** con **Ubuntu 24.04 LTS** en *Mexico Central*. Es potencia más que suficiente para correr **Frontend + Backend + Scikit-Learn + MySQL 8.0** (~700 MB RAM en total).
* **Puertos ya abiertos en `vm-sumaq-spa-nsg`:** `80` (HTTP), `443` (HTTPS), `22` (SSH), `3000`, `8000`, `3308/3309` y `8080/9090`. **No necesitas abrir puertos de entrada adicionales.**

### 2.2 Arquitectura Docker en Azure (Todo en 1 VM — Sin Vercel, Render ni Supabase)
```text
 [Celular / Laptop Profesor]
           │  HTTPS (Puerto 443 · Candado SSL obligatorio para Cámara 3D)
           ▼
   ┌───────────────┐   Subdominio gratis DuckDNS (ej. guardianpay-g3.duckdns.org)
   │  Caddy Proxy  │   Obtiene certificado Let's Encrypt automático
   └───────┬───────┘
           ├─── "/"         ──► [Contenedor Frontend] (React compilado + Nginx)
           └─── "/api", "/health" ──► [Contenedor Backend] (FastAPI + 120 Árboles .pkl)
                                             │
                                             ▼
                                     [Contenedor DB] (MySQL 8.0 + Volumen Persistente)
```

### 2.3 Local vs Levantado en Azure (Diferencias clave)

| Aspecto | En Local (Tu PC Windows) | Levantado en Azure VM (Ubuntu + Docker) |
| :--- | :--- | :--- |
| **Cómo se inicia** | Doble clic en `iniciar_guardianpay.bat` | `docker compose up -d --build` dentro de la VM |
| **URL de acceso** | `http://localhost:3000` | `https://tu-subdominio.duckdns.org` |
| **Cámara 3D (MediaPipe)** | Funciona en `localhost` (excepción de Chrome) | **Solo funciona en celular si tiene `https://`** (por eso usamos Caddy + DuckDNS) |
| **Base de datos** | MySQL local en tu Windows (`localhost:3306`) | Contenedor `mysql:8.0` con volumen persistente (`mysql_data`) |
| **Cómo subes cambios** | Editas en VS Code y pruebas directo | `git push` desde tu PC → entras por SSH → `git pull && docker compose up -d --build` |

### 2.4 Pasos resumidos para levantarlo (cuando el código esté listo)
1. En **DuckDNS.org** (entras con GitHub, gratis), creas un subdominio (ej. `guardianpay-utp`) apuntando a la **IP pública** de tu VM encendida.
2. Entras por SSH a tu VM: `ssh tu_usuario@IP_PUBLICA_AZURE` (con tu contraseña).
3. **Apagas el proyecto anterior (`sumaq-spa`)** para liberar los puertos `80` y `443`:
   ```bash
   cd ~/ruta-de-sumaq-spa && docker compose down
   ```
4. Clonas o actualizas GuardianPay y levantas Docker:
   ```bash
   cd ~/GuardianPayV1 && git pull origin unificacion
   cp backend/.env.example backend/.env   # Configurar SMTP y claves
   docker compose up -d --build
   ```

### 2.5 Casos de prueba después de levantarlo en Azure
* **Prueba 1 (HTTPS y Celular):** Abrir `https://tu-subdominio.duckdns.org` desde datos móviles en el celular. Verificar el candado SSL sin advertencias.
* **Prueba 2 (Biometría 3D móvil):** Enrolar y validar el rostro desde la cámara frontal del celular (comprueba que WebRTC + MediaPipe funcionan por HTTPS).
* **Prueba 3 (Persistencia):** Hacer una transferencia, ejecutar `docker compose restart`, volver a entrar y comprobar que el saldo y la auditoría siguen intactos.

### 2.6 Riesgos y Desventajas a cuidar
* ⚠️ **Choque de puertos `80` / `443` / `3306` con `sumaq-spa`:** Si `sumaq-spa` está corriendo en el `80`/`443`, Caddy de GuardianPay fallará al iniciar. Siempre haz `docker compose down` del otro proyecto primero (o usa el puerto `3307` interno dentro de Docker para MySQL de GuardianPay — dentro de la red Docker ni siquiera choca con el host).
* ⚠️ **IP Pública Dinámica al detener la VM:** En tu captura 1 la VM está *Detenida (desasignada)*. Al encenderla de nuevo antes de la exposición, revisa si cambió la IP en Azure y actualízala en DuckDNS (toma 10 segundos).
* ⚠️ **Gasto del bono de $100:** Mientras la VM esté *Detenida (desasignada)* no te cobra cómputo. Apágala siempre después de probar.

---

## 📧 3. INCREMENTO 2 · Correos Gmail + Magic Link + Auditoría del Dashboard (Santiago Mendizábal)

### 3.1 Análisis REAL del Dashboard actual (`DashboardAuditoria.jsx`) — ¿Está hardcodeado?

Se revisaron [DashboardAuditoria.jsx](file:///e:/INNOVACION/GuardianPayV1/frontend/src/components/DashboardAuditoria.jsx), [aiFraudEngine.js](file:///e:/INNOVACION/GuardianPayV1/frontend/src/services/aiFraudEngine.js#L607-L712) y [backend/main.py](file:///e:/INNOVACION/GuardianPayV1/backend/main.py#L815-L921). Este es el diagnóstico exacto:

#### ✅ Lo que SÍ es real (viene de MySQL / FastAPI):
* Las **4 tarjetas KPI principales** (`Total Evaluadas`, `Tasa de Fraude`, `Operaciones Aprobadas`, `Latencia Promedio`), el **Ranking de Variables de Fraude (XAI)** y la **tabla de las últimas 10 auditorías** SÍ consultan `GET /api/v1/dashboard/stats` leyendo la tabla `auditoria_ia` en MySQL. Cuando conecta bien, muestra el indicador verde `"MySQL & FastAPI Activo"`.

#### ❌ Lo que SÍ está hardcodeado o desfasado (Lo que Santiago debe corregir):
1. **Tarjeta "Modelo Random Forest" (líneas 381–401 de `DashboardAuditoria.jsx`):** Todo este bloque está **escrito a mano en HTML/JSX**, NO lee `backend/model/model_metadata.json` y además tiene **datos desactualizados** respecto al Sprint 3:
   * Línea 381: dice `"GuardianShield Predictor v3.4"` (el archivo `model_metadata.json` es `"3.0.0"`).
   * Línea 392: dice `≥ 0.94` fijo.
   * Línea 396: dice `≥ 91.2%` fijo (cuando `model_metadata.json` ya está en **`93.3%`**).
   * Línea 400: dice `60% Ratio` fijo (cuando ya usamos balanceo **SMOTE 50% - 50%**).
   * **Solución:** Que `/api/v1/dashboard/stats` en `backend/main.py` devuelva `"modelo": metadata` (leído de `model_metadata.json`) y el frontend lo muestre dinámicamente.
2. **Fallback silencioso a datos falsos (`aiFraudEngine.js` líneas 616–711):** Si el backend tarda >4 segundos o falla, muestra datos fijos de mentira (`55 operaciones`, `18.45 ms`, `OP-38709393`) aunque siga diciendo "Modo Demostración". Hay que subir el timeout en la nube a `8000 ms` y mostrar un aviso claro si no conectó.
3. **Bug de latencia `0 ms` (`DashboardAuditoria.jsx` línea 571):** Dice `Number(item.tiempoMs || item.tiempo_inferencia_ms || 18)`. Si la inferencia fue tan rápida que registró `0.0 ms`, JavaScript toma el `0` como falso y muestra **`18.0 ms` hardcodeado**. Cambiar `||` por `??`.
4. **Badge fijo `"10 registros"` (línea 450):** Dice `"10 registros"` aunque solo existan 2 o 3 auditorías en MySQL. Cambiar a `{ultimasAuditorias.length} registros`.
5. **Etiqueta fija `"Monto > S/ 200"` (línea 525 y `main.py` línea 855):** El dashboard sigue clasificando monto alto de forma fija en `> S/ 200`, aunque el motor real ya calcula desviación dinámica respecto al promedio de cada usuario.
6. **Bloqueo biométrico registra `monto_evaluado = 0.0` (`main.py` línea 1101):** Cuando fallas 3 veces la biometría, el registro en `auditoria_ia` guarda `S/ 0.00` en lugar del monto que intentó transferir. Conviene pasar el `monto` real desde el modal biométrico.

---

### 3.2 Implementación de Correos Gmail + Botón *"No fui yo — Congelar Cuenta"*

#### Flujo completo de los 3 correos:
1. **Correo 1 — Comprobante Digital (Transferencia Exitosa):** Cuando `POST /api/v1/transfer` se completa, `BackgroundTasks` envía al correo del emisor (`User.email`) un comprobante HTML con monto, receptor, código de operación y hora (sin afectar los `< 50 ms` de respuesta de la API).
2. **Correo 2 — Alerta Urgente + Magic Link (Score $\ge 70\%$ o 3er fallo biométrico):**
   * Al interceptarse una operación sospechosa (o al fallar 3 intentos biométricos), se genera un **token seguro firmado con HMAC-SHA256** (incluye `phone` + `expiración en 30 min` + firma con `SECRET_KEY`).
   * Se envía un correo urgente con los factores detectados (monto, hora, IP/distancia) y un botón rojo:
     `https://<PUBLIC_BASE_URL>/api/v1/auth/emergency-freeze?token=<TOKEN_FIRMADO>`
     **"🚨 NO FUI YO — CONGELAR MI CUENTA AHORA"**
3. **Correo 3 — Confirmación de Cuenta Congelada:**
   * Al tocar el botón desde Gmail en el celular, el endpoint `GET /api/v1/auth/emergency-freeze` verifica la firma HMAC y la expiración, actualiza en MySQL:
     `cuenta_bloqueada = True`, `bloqueada_hasta = now + 24h`, registra un log en `auditoria_ia` (`CONGELAMIENTO_POR_EMAIL`), devuelve una **página HTML limpia** confirmando el bloqueo, y dispara el correo de confirmación: *"Tu cuenta fue congelada preventivamente por 24 horas"*.

#### Local vs Levantado en Azure (Para Santiago):

| Variable / Comportamiento | En Local (Pruebas en tu PC) | Levantado en Azure (Docker) |
| :--- | :--- | :--- |
| **`PUBLIC_BASE_URL`** | `http://localhost:8000` (el botón del correo solo funcionará en esa misma PC) | `https://tu-subdominio.duckdns.org` (**el botón funciona desde cualquier celular en vivo**) |
| **`SMTP_EMAIL` / `SMTP_PASSWORD`** | Se ponen en `backend/.env` usando una **Contraseña de Aplicación** de Google (16 letras, con Verificación en 2 Pasos activada) | Se pasan en el `.env` de producción dentro de la VM (`docker compose`) |
| **Correo del usuario de prueba** | Actualizar el campo `email` en MySQL del usuario `Anthony Luque` (`987654321`) a un **Gmail real** tuyo (hoy en `init_db.py` dice `anthony.luque@guardianpay.pe`, que no existe) | Verificar que en la BD del contenedor también tenga un Gmail real |

#### Casos de prueba a verificar (Local y luego en Azure):
1. **Caso A (Transferencia normal):** Enviar S/ 20.00 a contacto conocido de día → llega **Correo 1 (Comprobante)** a la bandeja de Gmail en < 5 segundos.
2. **Caso B (Alerta + Magic Link desde celular):** Intentar enviar S/ 480.00 de madrugada / IP inusual → salta alerta roja en pantalla → llega **Correo 2 (Alerta Urgente)** al Gmail → tocar **"No fui yo — Congelar mi cuenta"** desde el celular → ver página HTML de confirmación + llegada de **Correo 3 (Confirmación)** → intentar iniciar sesión o transferir en GuardianPay y comprobar que la cuenta figura **congelada 24h**.
3. **Caso C (Token expirado o manipulado):** Cambiar 1 letra del `?token=...` en la URL → el endpoint debe responder HTTP `403` (*Enlace inválido o expirado*) y **no** congelar la cuenta.

#### Riesgos y Desventajas a cuidar (¡MUY IMPORTANTE!):
* 🚨 **Riesgo #1 — Posible bloqueo SMTP en *Azure for Students*:** Microsoft siempre bloquea el puerto `25` y en algunas cuentas gratuitas/estudiantiles de Azure **puede restringir el puerto saliente `587` (`smtp.gmail.com`)** para evitar spam.
  * **Plan de contingencia obligatorio:** En cuanto se suba a Azure, probar un envío desde el contenedor. Si `smtplib` da *Connection timed out* en puerto `587`, Santiago debe dejar listo en el mismo `mailer.py` un **modo fallback por API HTTPS (puerto `443`)** usando **Brevo** o **Resend** (plan gratuito, toma 5 minutos sacar API Key y puerto `443` **nunca** está bloqueado en Azure).
* ⚠️ **Riesgo #2 — Carpeta Spam:** Los primeros correos sin dominio corporativo pueden caer en *Promociones* o *Spam* de Gmail; revisar Spam antes de la exposición y marcar "No es spam".
* ⚠️ **Riesgo #3 — No usar contraseña normal de Gmail:** Google rechaza el login SMTP si no se usa una **App Password (16 caracteres)**.

---

## 🌍 4. INCREMENTO 3 · IP Real + Haversine + Mapa Interactivo "Viaje Imposible" (Jonathan Amanca)

### 4.1 Cómo está hoy vs Qué debe hacer Jonathan
* **Hoy:** En [TransferScreen.jsx](file:///e:/INNOVACION/GuardianPayV1/frontend/src/components/TransferScreen.jsx#L54) solo existen dos strings fijos (`"Arequipa"` y `"Inusual / IP Extranjera"`), y en [backend/main.py](file:///e:/INNOVACION/GuardianPayV1/backend/main.py#L645-L663) usa un diccionario `dist_map` fijo (`arequipa ↔ lima = 1010`, `ip extranjera = 4500`, default `800`). **No lee la IP real ni calcula distancia matemática real.**
* **Lo que implementará Jonathan (`backend/services/geo_service.py` + Frontend):**
  1. **Lectura de IP Real:** El backend extrae la IP del cliente desde `X-Forwarded-For` (enviado por Nginx/Caddy) o `request.client.host`. Consulta una API GeoIP gratuita (ej. `ip-api.com` o `ipwho.is`) con **caché en memoria** y **timeout máximo de 0.8 s** para no dañar la latencia `< 80 ms` del modelo.
  2. **Soporte de Coordenadas Reales `(lat, lng)` + Fórmula de Haversine:**
     * Se reemplaza `dist_map` por la **fórmula matemática real de Haversine**:
       $$d = 2R \cdot \arcsin\left(\sqrt{\sin^2\left(\frac{\Delta\phi}{2}\right) + \cos(\phi_1)\cos(\phi_2)\sin^2\left(\frac{\Delta\lambda}{2}\right)}\right)$$
     * Calcula la distancia exacta en **km** entre la ubicación de la última transacción completada y la actual, y la velocidad: $\text{km/h} = \frac{\text{distancia}}{\text{horas transcurridas}}$.
     * Si la distancia es $\ge 20\text{ km}$ y la velocidad supera el límite físico razonable (ej. `> 120 km/h`; es decir, **20 km en 1 minuto = 1,200 km/h**), activa `impossible_travel = True` y detalla la distancia y velocidad exactas.
  3. **Mapa Interactivo con Leaflet (`ImpossibleTravelMap.jsx`):**
     * Instalar `leaflet` y `react-leaflet` en `frontend/`.
     * Mostrar un mapa oscuro en `FraudAlertScreen.jsx` con **Pin A (Última ubicación)**, **Pin B (Ubicación actual / sospechosa)**, una **línea roja punteada** uniéndolos, los **km calculados por Haversine** y la **velocidad imposible (km/h)**.
  4. **Selector híbrido para Demo (Real + Simulación de Salto):**
     * En `TransferScreen.jsx`, por defecto usa **"Ubicación Real Detectada"** (tu IP pública en Azure o GPS del navegador si das permiso), **y mantiene botones de Simulación de Ataque VPN/Spoofing** (ej. *Otro Distrito +25 km*, *Lima 1,010 km*, *Miami VPN*) para poder demostrar en vivo el salto imposible de `> 20 km en 1 min` ante el jurado.

### 4.2 Local vs Levantado en Azure (Para Jonathan)

| Aspecto | En Local (`localhost`) | Levantado en Azure (Caddy + Nginx) |
| :--- | :--- | :--- |
| **IP que llega al Backend** | `127.0.0.1` (IP local, no existe en mapas GeoIP) → usar coordenadas base por defecto (ej. Arequipa `-16.4090, -71.5375`) o GPS HTML5 del navegador | **IP pública real** del celular o laptop del usuario en `X-Forwarded-For` → GeoIP devuelve ciudad, latitud y longitud reales |
| **Caddy / Nginx config** | No aplica (usa proxy de Vite en `vite.config.js`) | En `nginx.conf` / `Caddyfile` es **obligatorio** pasar `X-Forwarded-For` al backend para no ver solo la IP interna de Docker (`172.18.0.x`) |
| **Permiso de GPS del navegador** | Funciona en `localhost` | Funciona en celular **solo porque Azure tendrá `https://`** |

### 4.3 Casos de prueba a verificar
1. **Caso A (Operación normal en el mismo lugar):** Hacer 2 transferencias seguidas desde tu ubicación real (distancia < 5 km) → `impossible_travel = False` → **Aprobada**.
2. **Caso B (Salto de 20+ km en 1 minuto):** Hacer 1 transferencia desde tu ubicación base (Arequipa Centro) e inmediatamente otra seleccionando un nodo a >25 km (ej. La Joya / otra ciudad / Lima / VPN) → velocidad > 1,200 km/h → **Transacción interceptada + Mapa Leaflet dibujando la línea roja con los km y km/h exactos**.
3. **Caso C (Fallo de API externa GeoIP):** Simular sin internet o timeout de `ip-api.com` → el backend usa caché o fallback sin caerse y sigue respondiendo en `< 80 ms`.

### 4.4 Riesgos y Desventajas a cuidar (¡MUY IMPORTANTE!)
* 🚨 **Riesgo #1 — Imprecisión de IP en operadoras celulares de Perú:** Las redes móviles (Claro, Movistar, Entel, Bitel) asignan frecuentemente IPs cuya geolocalización apunta a **Lima** aunque estés físicamente en **Arequipa** u otra provincia. Si el sistema bloqueara ciegamente por cambio de IP móvil entre dos ciudades sin tolerancia, podría causar **falsos positivos**.
  * **Cómo mitigarlo:** Si el usuario acepta permiso de **GPS del navegador** (precisión de metros), priorizar GPS sobre GeoIP; y si solo hay IP, usar la IP como telemetría + factor de riesgo ponderado, dejando el bloqueo estricto por distancia corta (`20 km en 1 min`) verificable con GPS o con el selector de prueba VPN en la demo.
* 🚨 **Riesgo #2 — Degradación de latencia (< 80 ms):** Llamar síncronamente a una API GeoIP externa en cada `POST /api/v1/transfer` puede sumar 250–600 ms. **Obligatorio:** resolver y cachear la GeoIP en memoria por IP (ej. diccionario `geo_cache[ip]`) o al iniciar sesión, con `timeout=0.8s`.
* ⚠️ **Riesgo #3 — Límites de APIs GeoIP gratuitas:** `ip-api.com` gratuito funciona por HTTP (desde backend Python está bien, máx. 45 req/min) y no debe llamarse directo desde un frontend HTTPS por *Mixed Content*; **siempre consultarla desde el backend Python** y con caché.

---

## ✅ 5. Orden Recomendado de Ejecución para el Equipo

1. **Primero (Local):**
   * **Santiago** implementa `mailer.py` + arregla los 6 puntos hardcodeados de `DashboardAuditoria.jsx` y `main.py` → prueba correos con su Gmail local y hace `git push origin unificacion`.
   * **Jonathan** hace `git pull`, implementa `geo_service.py` (IP + Haversine) + `ImpossibleTravelMap.jsx` (Leaflet) → prueba ambos casos en local y hace `git push origin unificacion`.
2. **Segundo (Nube Azure — Tú):**
   * Haces `git pull origin unificacion`, agregamos `Dockerfile`s + `docker-compose.yml` + `Caddyfile` (pasando `X-Forwarded-For` y DuckDNS HTTPS).
   * Subimos todo a tu VM `vm-sumaq-spa` en Azure, probamos Gmail (verificando si puerto `587` pasa en *Azure for Students* o activando fallback HTTPS API), probamos la cámara 3D en celular y validamos el mapa en vivo.

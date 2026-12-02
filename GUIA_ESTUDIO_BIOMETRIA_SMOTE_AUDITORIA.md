# GUÍA MAESTRA DE ESTUDIO: GUARDIANPAY
## TRAZABILIDAD COMPLETA DE CÓDIGO, CARPETAS, ARCHIVOS Y FUNCIONES

Esta guía detalla de forma exhaustiva **en qué carpeta está cada archivo**, **qué función exacta se ejecuta**, **dónde se importa** y **cómo viajan los datos** paso a paso a través de la arquitectura de **GuardianPay**.

---

# PARTE 1: BIOMETRÍA FACIAL 3D Y EMBEDDINGS 128D

```mermaid
flowchart TD
    subgraph FRONTEND - CAPA DE INTERFAZ Y CAPTURA
        A["1. BiometricModal.jsx<br/>función: startCamera()"] -->|WebRTC stream| B["2. BiometricModal.jsx<br/>Canvas 2D renderLoop()"]
        B -->|Frame de video| C["3. mediapipeFace.js<br/>función: extractRealFaceDescriptorFromVideo()<br/>(Liveness Pasivo: piel y contraste)"]
        C -->|Fotograma válido| D["4. mediapipeFace.js<br/>función: createFaceMeshInstance()<br/>(Detecta 468 landmarks 3D)"]
        D -->|468 landmarks| E["5. mediapipeFace.js<br/>función: analyzeFacePose()<br/>(Valida postura: roll, yaw, pitch)"]
        E -->|Postura correcta| F["6. mediapipeFace.js<br/>función: extractBiometric128Vector()<br/>(38 puntos óseos x 3 = 114 + 14 ratios = 128D)"]
    end

    subgraph FRONTEND - CAPA DE SERVICIO HTTP
        F -->|Vector 128 floats| G["7. aiFraudEngine.js<br/>función: verificarBiometriaAPI()<br/>(o enrolarBiometriaAPI)<br/>axios.post('/api/v1/biometria/verificar')"]
    end

    subgraph BACKEND - MICROSERVICIO FASTAPI
        G -->|HTTP POST JSON| H["8. backend/main.py<br/>función: verify_facial_biometrics()<br/>(recibe VerifyBiometricsRequest)"]
        H -->|SELECT embedding_facial| I["9. MySQL: tabla 'usuarios'<br/>modelo: User (backend/models.py)"]
        I -->|Vector registrado| H
        H -->|Cotejo de vectores| J["10. backend/main.py<br/>función: compute_cosine_similarity()<br/>cos_sim = (A · B) / (||A|| * ||B||)"]
        J -->|Similitud >= 0.85?| K{"Decisión de Seguridad"}
        K -- SÍ --> L["Aprobado: Retorna verified = true"]
        K -- NO --> M["Fallo (+1): 3 fallos -> Bloquea Tx<br/>3 Tx bloqueadas -> Congela cuenta 24h"]
    end
```

---

### 1.1 Mapeo de Herramientas: Carpeta, Archivo, Importación y Función

| Herramienta | ¿En qué carpeta y archivo está? | ¿Dónde se importa o inicializa? | ¿Qué función exacta la ejecuta? | ¿Qué hace exactamente? |
| :--- | :--- | :--- | :--- | :--- |
| **Google MediaPipe FaceMesh** | `frontend/src/services/mediapipeFace.js` | Se carga desde CDN (`jsdelivr.net/npm/@mediapipe/face_mesh`) en la función `waitForMediaPipe()` | `createFaceMeshInstance(onResultsCallback)` | Inicializa el motor de visión artificial en el navegador. Detecta la malla geométrica facial de **468 puntos tridimensionales** $(X, Y, Z)$ en tiempo real sin enviar imágenes al servidor. |
| **WebRTC / MediaDevices** | `frontend/src/components/BiometricModal.jsx` y `BiometricEnrollModal.jsx` | API nativa del navegador: `navigator.mediaDevices.getUserMedia` | `startCamera()` | Solicita permiso al usuario y abre el flujo de video en vivo de la cámara web (60 fps, 640x480). |
| **Canvas 2D** | `frontend/src/components/BiometricModal.jsx` y `frontend/src/services/mediapipeFace.js` | Se obtiene con `canvasRef.current.getContext('2d')` | `drawMediaPipeMesh()` y `extractRealFaceDescriptorFromVideo()` | Dibuja la malla facial animada en pantalla, extrae fotogramas en memoria y analiza contraste y tonos RGB para liveness. |
| **FastAPI + NumPy** | `backend/main.py` | Cabecera del archivo: `from fastapi import FastAPI` e `import numpy as np` | `compute_cosine_similarity()` y `verify_facial_biometrics()` | Microservicio backend en Python. Resuelve el álgebra vectorial (producto punto y normas L2) en menos de 2 milisegundos y gestiona los bloqueos. |
| **MySQL (SQLAlchemy ORM)** | `backend/models.py` y `backend/main.py` | En `backend/models.py` (clase `User`), inyectado con `db: Session = Depends(get_db)` | `db.query(User).filter(...)` y `db.commit()` | Persiste el vector de 128 floats en la columna `usuarios.embedding_facial` como texto JSON irreversible. |

---

### 1.2 Trazabilidad Paso a Paso del Flujo (Paso a Paso con Código)

#### PASO 1: Webcam captura el rostro en vivo
* **Carpeta y Archivo:** `frontend/src/components/BiometricModal.jsx` (Líneas 60-121)
* **Función:** `startCamera()`
* **Cómo funciona:** Llama a `navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" } })`. Al obtener el stream de video, lo asigna a `videoRef.current.srcObject` y ejecuta `videoRef.current.play()`.

#### PASO 2: Liveness pasivo (¿Hay una persona real frente a la cámara?)
* **Carpeta y Archivo:** `frontend/src/services/mediapipeFace.js` (Líneas 261-320)
* **Función:** `extractRealFaceDescriptorFromVideo(video, canvas)`
* **Importado en:** `frontend/src/components/BiometricModal.jsx` (Línea 22)
* **Cómo funciona:**
  1. Toma un fotograma del video en un canvas oculto de 240x240 px.
  2. Lee los píxeles RGB con `ctx.getImageData()`.
  3. Calcula la **desviación estándar de luminancia** ($\sigma \ge 16.0$) y el **porcentaje de tonos de piel humana** ($\ge 10\%$).
  4. Si el usuario apunta a una pared plana, un papel o tapa la cámara, devuelve `{ hasFace: false, reason: "Pared o superficie plana sin rostro" }`, impidiendo validar vectores falsos.

#### PASO 3: MediaPipe detecta los 468 puntos 3D
* **Carpeta y Archivo:** `frontend/src/services/mediapipeFace.js` (Líneas 38-59)
* **Función:** `createFaceMeshInstance(onResultsCallback)`
* **Invocado en:** `frontend/src/components/BiometricModal.jsx` dentro del hook `useEffect` (`initMediaPipe()`, Línea 133).
* **Cómo funciona:** Instancia `new window.FaceMesh(...)` con `maxNumFaces: 1`. Cada vez que la GPU procesa un fotograma, dispara `onResultsCallback(results)`, entregando un array de 468 objetos `{ x, y, z }`.

#### PASO 4: Validación de pose (¿Miras de frente?)
* **Carpeta y Archivo:** `frontend/src/services/mediapipeFace.js` (Líneas 65-159)
* **Función:** `analyzeFacePose(landmarks)`
* **Cómo funciona:** Evalúa los ángulos de la cabeza:
  - **Roll (inclinación lateral):** `Math.abs(rollDeg) <= 13.5°`.
  - **Yaw (giro lateral):** Ratio simétrico entre $0.45$ y $2.2$.
  - **Pitch (inclinación arriba/abajo):** Ratio entre $0.40$ y $0.80$.
  - Si la cabeza está inclinada o girada, `BiometricModal.jsx` actualiza el estado `setPoseFeedback` mostrando: *"Pon recto el rostro"* o *"Mira de frente a la cámara"*.

#### PASO 5: Extracción del vector de 128 dimensiones
* **Carpeta y Archivo:** `frontend/src/services/mediapipeFace.js` (Líneas 166-253)
* **Función:** `extractBiometric128Vector(landmarks)`
* **Constante usada:** `KEY_38_LANDMARKS` (Líneas 8-21 de `mediapipeFace.js`)
* **Cómo funciona la reducción matemática:**
  1. **38 puntos anatómicos clave $\times 3$ coordenadas $(X, Y, Z) = \mathbf{114 \text{ valores}}$:**
     - Toma el puente nasal (`landmark 168`) como origen $(0,0,0)$.
     - Divide todas las coordenadas entre la distancia interpupilar (`eyeDist`) para que no dependa de qué tan lejos estés de la cámara.
     - Aplica una rotación 2D con el ángulo de los ojos para alinear la cara horizontalmente.
  2. **14 ratios morfométricos antropométricos:** Proporción alto/ancho de la cara, distancia nariz-mentón, separación de cejas, profundidad Z de la nariz, etc.
  3. **Total:** $114 + 14 = \mathbf{128 \text{ dimensiones}}$.
  4. **Normalización L2:** Se divide cada valor por la norma euclidiana (`Math.hypot`), creando un **vector unitario** de magnitud $1.0$.
  5. En `BiometricModal.jsx`, estos vectores se promedian en `collectedVectorsRef.current`.

#### PASO 6: Envío por HTTP (Enrolamiento o Verificación)
* **Carpeta y Archivo:** `frontend/src/services/aiFraudEngine.js` (Líneas 505-558)
* **Funciones:**
  - **Para Enrolar:** `enrolarBiometriaAPI(phone, embedding)` $\rightarrow$ Envía `axios.post('/api/v1/biometria/enrolar', { phone, embedding })`.
  - **Para Verificar:** `verificarBiometriaAPI(phone, embedding, threshold = 0.85)` $\rightarrow$ Envía `axios.post('/api/v1/biometria/verificar', { phone, embedding, threshold })`.
* **Invocado en:**
  - `BiometricEnrollModal.jsx` $\rightarrow$ función `finishEnrollment()` (Línea 322).
  - `BiometricModal.jsx` $\rightarrow$ función `triggerBiometricVerification()` (Línea 338).

#### PASO 7: Cotejo en Backend, Similitud Coseno y Decisión de Seguridad
* **Carpeta y Archivo:** `backend/main.py` (Líneas 951-1155)
* **Funciones:**
  - `compute_cosine_similarity(vec_a, vec_b)` (Línea 951).
  - `verify_facial_biometrics(payload, db)` (Línea 1016).
* **Cómo funciona:**
  1. FastAPI busca al usuario en MySQL: `user = db.query(User).filter(User.phone == payload.phone).first()`.
  2. Deserializa el vector enrolado: `vector_guardado = json.loads(user.embedding_facial)`.
  3. Ejecuta la **Similitud Coseno**:
     ```python
     # backend/main.py (Línea 964)
     cos_sim = np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))
     ```
  4. Compara contra el umbral: `is_verified = bool(similarity >= threshold)`.
  5. **Regla de Bloqueo Bancario:**
     - Si coincide: Restablece contadores de fallo a 0.
     - Si no coincide: `user.intentos_fallidos_biometria += 1`.
     - Al 3er intento fallido consecutivo: la transacción se bloquea (`user.bloqueos_transaccion_consecutivos += 1`) y se registra en `auditoria_ia`.
     - Al acumular 3 transacciones bloqueadas: `user.cuenta_bloqueada = True`, `user.bloqueada_hasta = datetime.utcnow() + timedelta(hours=24)`.

---

# PARTE 2: BALANCEO SMOTE Y REENTRENAMIENTO (`entrenar_smote.py`)

```mermaid
flowchart TD
    subgraph SCRIPT MLOPS - RAIZ DEL PROYECTO
        A["entrenar_smote.py<br/>Lectura/Generación: 15,000 transacciones<br/>(13,138 legítimas / 1,862 fraudes = 12.41% desbalance)"] --> B["train_test_split(..., test_size=0.20, stratify=y)<br/>sklearn.model_selection"]
        B --> C["Train Set (12,000 tx)<br/>• 10,510 legítimas<br/>• 1,490 fraudes"]
        B --> D["Test Set Ciego Real (3,000 tx)<br/>• 2,628 legítimas<br/>• 372 fraudes reales (¡INTACTO!)"]
        C --> E["SMOTE(k_neighbors=5, random_state=42)<br/>imblearn.over_sampling.SMOTE<br/>fit_resample(X_train, y_train)"]
        E --> F["Train Set Balanceado 1:1 (21,020 tx)<br/>• 10,510 legítimas (50%)<br/>• 10,510 fraudes sintéticos (50%)"]
        F --> G["RandomForestClassifier(n_estimators=120, max_depth=10)<br/>sklearn.ensemble.RandomForestClassifier<br/>rf.fit(X_train_res, y_train_res)"]
        G --> H["Evaluación en Test Real (3,000 tx)<br/>rf.predict_proba(X_test)"]
        D -.-> H
        H --> I["Cálculo de Métricas:<br/>• ROC-AUC = 94.8%<br/>• Recall Fraude = 93.3% (347/372 detectados)<br/>• Omitidos = 6.7% (25/372 FN)"]
    end

    subgraph ARCHIVOS GENERADOS EN backend/model/
        I --> J1["1. random_forest_fraud.pkl (joblib.dump)"]
        I --> J2["2. model_metadata.json (json.dump v3.0.0)"]
        I --> J3["3. curva_roc.png (plt.savefig)"]
        I --> J4["4. matriz_confusion.png (ConfusionMatrixDisplay)"]
    end

    subgraph CONSUMO EN PRODUCCIÓN - FASTAPI
        J1 --> K["backend/main.py (Línea 83)<br/>rf_model = joblib.load('backend/model/random_forest_fraud.pkl')"]
        J2 --> K
    end
```

---

### 2.1 Mapa de Archivos y Carpetas del Pipeline MLOps

* **Script de Ejecución:** `E:\INNOVACION\GuardianPayV1\entrenar_smote.py` (Script autónomo en la raíz).
* **Carpeta y Archivo de Dataset:** `backend/data/dataset_transacciones_guardianpay.csv` (15,000 transacciones).
* **Carpeta de Salida de Artefactos:** `backend/model/`
* **Archivo que consume el modelo en vivo:** `backend/main.py` (Línea 83: `rf_model = joblib.load(MODEL_PATH)`).

---

### 2.2 Trazabilidad de Funciones y Módulos de `entrenar_smote.py`

| Paso del Pipeline | Librería y Módulo | Función / Método Invocado | Líneas en `entrenar_smote.py` | ¿Qué hace exactamente? |
| :--- | :--- | :--- | :--- | :--- |
| **1. Carga y Features** | `pandas`, `numpy` | `pd.DataFrame()`, `df.to_csv()` | Líneas 40-123 | Define las 7 variables analizadas (`monto`, `hora`, `es_madrugada`, `es_contacto_nuevo`, `es_ubicacion_inusual`, `saldo_previo`, `intentos_fallidos`) y genera el dataset de 15,000 transacciones con 12.41% de fraude real. |
| **2. Partición Estratificada** | `sklearn.model_selection` | `train_test_split(X, y, test_size=0.20, stratify=y, random_state=42)` | Líneas 124-138 | Separa el 80% para entrenar (12,000 filas) y el 20% para prueba ciega (3,000 filas: 2,628 legítimas y 372 fraudes). |
| **3. Balanceo Sintético** | `imblearn.over_sampling` | `smote = SMOTE(k_neighbors=5)` $\rightarrow$ `smote.fit_resample(X_train, y_train)` | Líneas 139-150 | **Aplica SMOTE únicamente sobre `X_train`**. Genera 9,020 fraudes sintéticos por interpolación entre vecinos cercanos ($k=5$), igualando la clase a 10,510 vs 10,510 (50%/50%). **`X_test` jamás se toca** para evitar Data Leakage. |
| **4. Ajuste del Ensamble** | `sklearn.ensemble` | `rf = RandomForestClassifier(n_estimators=120, max_depth=10, min_samples_split=2)` $\rightarrow$ `rf.fit(...)` | Líneas 151-166 | Entrena un bosque de 120 árboles de decisión regularizados con profundidad máxima de 10 nodos. |
| **5. Evaluación en Test** | `sklearn.metrics` | `rf.predict_proba(X_test)`, `roc_curve()`, `auc()`, `recall_score()` | Líneas 167-200 | Evalúa las 3,000 transacciones de prueba reales. Obtiene **ROC-AUC = 94.8%**, **Recall = 93.3%** (347 de 372 atrapados) y **Falsos Negativos = 6.7%** (solo 25 omitidos). |
| **6. Gráficas de Auditoría** | `matplotlib.pyplot` | `plt.subplots()`, `fig.savefig('backend/model/curva_roc.png')`, `ConfusionMatrixDisplay` | Líneas 201-231 | Genera y guarda las gráficas oficiales `curva_roc.png` y `matriz_confusion.png`. |
| **7. Exportación a Producción** | `joblib`, `json` | `joblib.dump(rf, 'backend/model/random_forest_fraud.pkl')`, `json.dump(metadata, ...)` | Líneas 232-264 | Serializa el binario del modelo y genera el archivo `model_metadata.json` con la versión 3.0.0. |

---

### 2.3 Comparativa Técnica: Sprint 2 vs. Sprint 3

| Parámetro / Métrica | Sprint 2 (Modelo Anterior) | Sprint 3 (Modelo con SMOTE) | Archivo / Función Responsable |
| :--- | :--- | :--- | :--- |
| **Balanceo de Datos** | Sin balanceo (12.4% fraude) | **SMOTE 1:1 (50% / 50%, $k=5$)** | `entrenar_smote.py` $\rightarrow$ `SMOTE.fit_resample()` |
| **Recall en Fraude** | 68.5% | **93.3% (93.2%)** | `entrenar_smote.py` $\rightarrow$ `tp / (tp + fn)` |
| **Fraudes Omitidos (FN)** | 31.5% (117 fraudes escapaban) | **< 6.8% (solo 25 escaparon)** | `entrenar_smote.py` $\rightarrow$ `fn / (tp + fn)` |
| **ROC-AUC** | 82.0% | **94.8% (0.948)** | `sklearn.metrics.auc(fpr, tpr)` |
| **Número de Árboles** | 100 estimadores | **120 estimadores** | `RandomForestClassifier(n_estimators=120)` |
| **Profundidad Máxima** | `max_depth=8` | **`max_depth=10`** | `RandomForestClassifier(max_depth=10)` |
| **Archivos Reemplazados** | Modelos obsoletos en `backend/model/respaldo_modelo/` | `random_forest_fraud.pkl`, `model_metadata.json`, `curva_roc.png`, `matriz_confusion.png` | Directorio `backend/model/` |

---

# PARTE 3: DASHBOARD DE AUDITORÍA IA & SOC

```mermaid
flowchart TD
    subgraph CAPA 1 - ORIGEN Y RECOPILACIÓN DE DATOS
        A["backend/main.py<br/>función: transfer_money() (POST /api/v1/transferencias)<br/>función: verify_facial_biometrics() (POST /api/v1/biometria/verificar)"] -->|Inserta fila de auditoría| B["MySQL: tabla 'auditoria_ia'<br/>modelo: AuditoriaIA (backend/models.py)"]
    end

    subgraph CAPA 2 - EXPOSICIÓN DE ESTADÍSTICAS EN FASTAPI
        B -->|Consulta SQL agregada| C["backend/main.py<br/>función: get_dashboard_stats()<br/>endpoint: GET /api/v1/dashboard/stats<br/>(Calcula totales, % fraude, avg latency y ranking)"]
    end

    subgraph CAPA 3 - SERVICIO CLIENTE FRONTEND
        C -->|Respuesta JSON| D["frontend/src/services/aiFraudEngine.js<br/>función: obtenerEstadisticasDashboardAPI()<br/>axios.get('/api/v1/dashboard/stats')"]
    end

    subgraph CAPA 4 - INTERFAZ DE USUARIO REACT (SOC)
        D -->|Datos analíticos| E["frontend/src/components/DashboardAuditoria.jsx<br/>función: fetchStats() (Hook useEffect)"]
        E --> F["1. Tarjetas KPI: Total Evaluado, Aprobadas, Interceptadas, Latencia"]
        E --> G["2. Ranking de Factores XAI: Madrugada, Contacto Nuevo, Monto, Ubicación"]
        E --> H["3. Tabla de Supervisión SOC en Vivo: 10 últimas auditorías"]
        E --> I["4. Anonimización PCI-DSS:<br/>maskUserName(), maskPhone(), maskOperationCode()"]
    end
```

---

### 3.1 Trazabilidad del Flujo de Auditoría: De MySQL a la Pantalla de React

#### PASO 1: ¿Dónde y qué archivo recopila los datos?
* **Base de Datos:** MySQL, tabla `auditoria_ia`.
* **Definición de Modelo ORM:** `backend/models.py` (Líneas 55-80, clase `AuditoriaIA`).
* **Archivos y Funciones que insertan los registros:**
  1. `backend/main.py` $\rightarrow$ función `transfer_money()` (Línea 740): Cada vez que un usuario intenta transferir dinero, la IA evalúa el riesgo y se inserta un registro con `monto_evaluado`, `hora_transaccion`, `es_madrugada`, `es_contacto_nuevo`, `es_ubicacion_inusual`, `score_obtenido`, `decision_ia` y `tiempo_inferencia_ms`.
  2. `backend/main.py` $\rightarrow$ función `verify_facial_biometrics()` (Líneas 1098-1111): Si se acumulan 3 fallos consecutivos en la biometría, crea un registro de auditoría con código `BLOQ-BIO-timestamp`, severidad `CRÍTICO` y decisión `TRANSACCION_BLOQUEADA_BIOMETRIA`.

#### PASO 2: ¿Qué endpoint y función expone los datos agregados?
* **Carpeta y Archivo Backend:** `backend/main.py` (Líneas 815-922)
* **Endpoint HTTP:** `GET /api/v1/dashboard/stats`
* **Función:** `get_dashboard_stats(db: Session = Depends(get_db))`
* **Qué calcula en MySQL con SQLAlchemy:**
  - `total_evaluaciones = db.query(AuditoriaIA).count()`
  - `bloqueados = db.query(AuditoriaIA).filter(...).count()`
  - `avg_latency = db.query(func.avg(AuditoriaIA.tiempo_inferencia_ms)).scalar()`
  - Ranking de frecuencia de las variables detonantes: `conteo_madrugada`, `conteo_contacto`, `conteo_ubicacion`, `conteo_monto_alto`.
  - `ultimas = db.query(AuditoriaIA).order_by(AuditoriaIA.id.desc()).limit(10).all()`.

#### PASO 3: ¿Qué servicio frontend hace la petición?
* **Carpeta y Archivo Frontend:** `frontend/src/services/aiFraudEngine.js` (Líneas 607-640)
* **Función:** `obtenerEstadisticasDashboardAPI()`
* **Cómo funciona:**
  Ejecuta `axios.get('http://localhost:8000/api/v1/dashboard/stats')`. Si el backend responde, entrega los datos reales; si el servidor está en mantenimiento, entrega un fallback seguro de métricas analíticas.

#### PASO 4: ¿Qué componente React lo muestra y qué funciones tiene?
* **Carpeta y Archivo:** `frontend/src/components/DashboardAuditoria.jsx`
* **Hook de Carga:** `useEffect` ejecuta la función `fetchStats()` (Línea 67) al montar la vista o pulsar el botón de recarga.
* **Módulos y Funciones dentro del componente:**
  1. **Enmascaramiento de Privacidad (PCI-DSS / Ley 29733):**
     - `maskUserName(name)` (Línea 33): Convierte `"Anthony Luque"` en `"An***y Lu***e"`.
     - `maskPhone(phone)` (Línea 43): Convierte `"987654321"` en `"987 *** *21"`.
     - `maskOperationCode(code)` (Línea 52): Convierte `"OP-1715893021"` en `"OP-17***21"`.
  2. **Tarjetas KPI Superiores (Líneas 142-205):** Muestran Total Evaluado, Operaciones Aprobadas (badge verde), Fraudes Interceptados (badge rojo) y Latencia Promedio (ms).
  3. **Ranking de Variables de Riesgo (Explainable AI - Líneas 207-280):** Barras porcentuales que explican al oficial de seguridad qué patrones provocaron las alertas (Horario de Madrugada, Contacto Nuevo, Monto Elevado, Geolocalización).
  4. **Tabla de Supervisión SOC en Vivo (Líneas 282-450):** Lista en tiempo real las últimas 10 transacciones con badges de severidad (`BAJO`, `MEDIO`, `ALTO`, `CRÍTICO`) y botones de inspección forense.

---

# RESUMEN RÁPIDO DE CARPETAS Y ARCHIVOS PARA ESTUDIAR

| Componente | Carpeta / Archivo | Funciones Clave a Mencionar |
| :--- | :--- | :--- |
| **Cámara y Modal** | `frontend/src/components/BiometricModal.jsx` | `startCamera()`, `triggerBiometricVerification()` |
| **MediaPipe y 128D** | `frontend/src/services/mediapipeFace.js` | `createFaceMeshInstance()`, `analyzeFacePose()`, `extractBiometric128Vector()`, `extractRealFaceDescriptorFromVideo()` |
| **Llamadas API Frontend** | `frontend/src/services/aiFraudEngine.js` | `enrolarBiometriaAPI()`, `verificarBiometriaAPI()`, `obtenerEstadisticasDashboardAPI()` |
| **Backend & Coseno** | `backend/main.py` | `compute_cosine_similarity()`, `verify_facial_biometrics()`, `enroll_facial_biometrics()`, `get_dashboard_stats()` |
| **Modelos MySQL** | `backend/models.py` | Clase `User` (columna `embedding_facial`) y clase `AuditoriaIA` |
| **Reentrenamiento SMOTE**| `entrenar_smote.py` (raíz) | `train_test_split()`, `SMOTE.fit_resample()`, `RandomForestClassifier.fit()`, `joblib.dump()` |
| **Artefactos del Modelo** | `backend/model/` | `random_forest_fraud.pkl`, `model_metadata.json`, `curva_roc.png`, `matriz_confusion.png` |
| **Dashboard SOC** | `frontend/src/components/DashboardAuditoria.jsx` | `fetchStats()`, `maskUserName()`, `maskPhone()`, `maskOperationCode()` |

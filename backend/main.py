import os
import json
import re
import random
from datetime import datetime, timedelta
from typing import Optional, Union, List, Dict, Any

from fastapi import FastAPI, HTTPException, Depends, Query, BackgroundTasks, Request
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import func
import joblib
import pandas as pd
import numpy as np

import sys
import warnings
warnings.filterwarnings("ignore")

# Configurar stdout para evitar errores de codificación en Windows
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Importar configuración de Base de Datos y Modelos
from database import engine, Base, SessionLocal, get_db
from models import User, Transaction, AuditoriaIA, ContactoFrecuente, Usuario, Transferencia
from init_db import init_db
from services.mailer import (
    verify_freeze_token,
    send_transfer_receipt,
    send_fraud_alert_email,
    send_freeze_confirmation_email
)
from services.geo_service import (
    extract_client_ip,
    resolve_ip_geolocation,
    haversine_distance_km,
    resolve_coordinates_for_location_string,
    evaluate_impossible_travel,
    DEFAULT_BASE_GEO,
    KNOWN_NODES
)
import hashlib

def hash_pin(pin: str) -> str:
    salt = os.urandom(16).hex()
    hashed = hashlib.pbkdf2_hmac('sha256', pin.encode(), salt.encode(), 100000).hex()
    return f"pbkdf2:{salt}:{hashed}"

def verify_pin(plain_pin: str, stored_pin: str) -> bool:
    if not stored_pin.startswith("pbkdf2:"):
        return plain_pin == stored_pin
    try:
        _, salt, hashed = stored_pin.split(":")
        calc = hashlib.pbkdf2_hmac('sha256', plain_pin.encode(), salt.encode(), 100000).hex()
        return calc == hashed
    except Exception:
        return False

# Inicializar tablas y usuarios si no existen
try:
    init_db()
except Exception as err:
    print(f"[WARN] Error inicializando DB: {err}")

# Rutas de archivos
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "model", "random_forest_fraud.pkl")
METADATA_PATH = os.path.join(BASE_DIR, "model", "model_metadata.json")

# Inicialización de FastAPI
app = FastAPI(
    title="GuardianPay AI - Core Banking & Fraud Detection Microservice",
    description="Microservicio bancario transaccional con inferencia predictiva en tiempo real con Random Forest y persistencia en MySQL.",
    version="3.0.0"
)

# Configuración de CORS para aceptar peticiones desde React (Vercel y Localhost)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Cargar Modelo y Metadatos en Memoria
rf_model = None
metadata = {}
feature_importances_map = {}

try:
    if os.path.exists(MODEL_PATH):
        rf_model = joblib.load(MODEL_PATH)
        print(f"[OK] Modelo Random Forest cargado exitosamente desde {MODEL_PATH}")
    else:
        print(f"[WARN] No se encontro el modelo en {MODEL_PATH}")

    if os.path.exists(METADATA_PATH):
        with open(METADATA_PATH, "r", encoding="utf-8") as f:
            metadata = json.load(f)
        print(f"[OK] Metadatos cargados: {metadata.get('model_name')} v{metadata.get('version')}")
except Exception as e:
    print(f"[ERROR] Error al cargar modelo o metadatos: {e}")

if rf_model is not None and hasattr(rf_model, "feature_importances_") and "features" in metadata:
    feature_importances_map = dict(zip(metadata["features"], rf_model.feature_importances_))


# ---------------------------------------------------------------------------
# Esquemas Pydantic
# ---------------------------------------------------------------------------
class TransactionRequest(BaseModel):
    monto: float = Field(..., description="Monto en Soles (S/)", example=250.0)
    hora: Union[int, str] = Field(..., description="Hora de la transacción (0-23 o string '03:45')", example="03:45")
    es_madrugada: Optional[int] = Field(None, description="1 si es madrugada (00:00-05:59), 0 si no", example=1)
    es_contacto_nuevo: Optional[int] = Field(0, description="1 si es contacto no frecuente, 0 si registrado", example=1)
    es_ubicacion_inusual: Optional[int] = Field(0, description="1 si la IP o ubicación es anómala, 0 habitual", example=1)
    saldo_previo: Optional[float] = Field(1500.0, description="Saldo disponible antes de transferir", example=1800.0)
    intentos_fallidos: Optional[int] = Field(0, description="Intentos de PIN erróneos", example=0)


class FactorItem(BaseModel):
    id: str
    name: str
    description: str
    weight: float
    applied: bool
    category: str
    severity: str


class PredictionResponse(BaseModel):
    rawScore: float
    score: float
    isBlocked: bool
    riskLevel: str
    decision: str
    badgeColor: str
    factors: List[FactorItem]
    activeAnomalies: List[FactorItem]
    evaluatedAt: str
    modelConfidence: str
    modelVersion: str
    executionTimeMs: float
    impossibleTravelData: Optional[Dict[str, Any]] = None


class RegisterRequest(BaseModel):
    dni: str = Field(..., min_length=8, max_length=8, description="DNI peruano de 8 dígitos", example="72849102")
    name: str = Field(..., min_length=3, description="Nombre completo", example="Anthony Luque")
    phone: str = Field(..., min_length=9, max_length=9, description="Teléfono celular de 9 dígitos", example="987654321")
    pin: str = Field("123456", min_length=6, max_length=6, description="PIN numérico de 6 dígitos")
    birth_date: Optional[str] = Field("1999-05-15", description="Fecha de nacimiento AAAA-MM-DD")
    email: Optional[str] = Field(None, description="Correo electrónico")
    initial_balance: Optional[float] = Field(500.0, description="Saldo inicial promocional")
    embedding: Optional[List[float]] = Field(None, description="Vector biométrico 128D si se enroló durante el registro")


class LoginRequest(BaseModel):
    phone: str = Field(..., min_length=9, max_length=9, example="987654321")
    pin: str = Field("123456", min_length=6, max_length=6, example="123456")


class EnrollBiometricsRequest(BaseModel):
    phone: str = Field(..., min_length=9, max_length=9, description="Teléfono celular del titular", example="987654321")
    embedding: List[float] = Field(..., description="Vector biométrico de 128 flotantes extraído por Google MediaPipe")
    source: Optional[str] = Field("GOOGLE_MEDIAPIPE_3D", description="Fuente de captura")


class VerifyBiometricsRequest(BaseModel):
    phone: str = Field(..., min_length=9, max_length=9, description="Teléfono celular del emisor", example="987654321")
    embedding: List[float] = Field(..., description="Vector facial extraído en vivo frente a la WebCam")
    threshold: Optional[float] = Field(0.85, ge=0.50, le=0.99, description="Umbral mínimo de similitud del coseno (por defecto 85%)")
    monto: Optional[float] = Field(0.0, description="Monto de la transacción asociada al desafío")


class TransferExecutionRequest(BaseModel):
    sender_phone: str = Field(..., example="987654321")
    recipient_phone: str = Field(..., example="981234567")
    amount: float = Field(..., gt=0, example=50.0)
    hora: str = Field("14:30", example="14:30")
    location: str = Field("Arequipa", example="Arequipa")
    force_approve: Optional[bool] = Field(False, description="Aprobación forzada tras escaneo biométrico exitoso")
    latitude: Optional[float] = Field(None, example=-16.409047, description="Latitud real o simulada del cliente")
    longitude: Optional[float] = Field(None, example=-71.537451, description="Longitud real o simulada del cliente")
    client_ip: Optional[str] = Field(None, example="190.237.12.45", description="IP del cliente detectada en frontend")
    is_gps: Optional[bool] = Field(False, description="True si las coordenadas provienen del GPS del navegador")
    simulated_delta_minutes: Optional[float] = Field(None, description="Delta simulado en minutos para demostración de viaje imposible")
    ignore_velocity: Optional[bool] = Field(False, description="Desactiva temporalmente la regla de ráfaga en 15 min para pruebas")


class UpdateProfileRequest(BaseModel):
    phone: str = Field(..., min_length=9, max_length=9, description="Teléfono celular del usuario")
    name: str = Field(..., min_length=3, max_length=120, description="Nombre completo del titular")
    email: Optional[str] = Field("", description="Correo electrónico para alertas y comprobantes")
    birth_date: Optional[str] = Field(None, description="Fecha de nacimiento AAAA-MM-DD")


# ---------------------------------------------------------------------------
# Funciones Auxiliares de Inferencia
# ---------------------------------------------------------------------------
def parse_hour(hora_val: Union[int, str]) -> int:
    if isinstance(hora_val, int):
        return max(0, min(23, hora_val))
    if isinstance(hora_val, str):
        match = re.search(r"(\d{1,2}):?", hora_val)
        if match:
            h = int(match.group(1))
            return max(0, min(23, h))
    return 14


def compute_ai_risk(
    monto_val: float,
    hour_int: int,
    es_madrugada: int,
    es_contacto: int,
    es_ubicacion: int,
    saldo_val: float = 1500.0,
    intentos_val: int = 0,
    velocity_count_15m: int = 0,
    impossible_travel: bool = False,
    impossible_travel_detail: str = "",
    monto_promedio_historico: float = 80.0
) -> PredictionResponse:
    start_time = datetime.now()

    if rf_model is None:
        raise HTTPException(status_code=503, detail="Modelo Random Forest no cargado.")

    features_list = metadata.get("features", [
        "monto", "hora", "es_madrugada", "es_contacto_nuevo",
        "es_ubicacion_inusual", "saldo_previo", "intentos_fallidos"
    ])

    input_data = pd.DataFrame([{
        "monto": monto_val,
        "hora": hour_int,
        "es_madrugada": es_madrugada,
        "es_contacto_nuevo": es_contacto,
        "es_ubicacion_inusual": es_ubicacion,
        "saldo_previo": min(float(saldo_val), 2500.0),
        "intentos_fallidos": intentos_val
    }])[features_list]

    prob_array = rf_model.predict_proba(input_data)[0]
    prob_fraud = float(prob_array[1])
    base_score = round(prob_fraud * 100, 1)

    # -----------------------------------------------------------------------
    # MEJORA SITUACIONAL EN TIEMPO REAL: Viaje Imposible + Velocity Burst
    # -----------------------------------------------------------------------
    score = base_score

    # 1. Regla de Viaje Imposible (Detección de teletransportación geográfica / VPN)
    if impossible_travel:
        score = max(score, 88.5)

    # 2. Regla de Frecuencia / Velocity Attack (Ataque de hormigueo en 15 min)
    if velocity_count_15m >= 3:
        score = max(score, 84.0)
    elif velocity_count_15m == 2:
        score = min(100.0, score + 28.0)

    # 3. Desviación dinámica de gasto habitual según el perfil de cada usuario
    ratio_gasto = monto_val / max(monto_promedio_historico, 15.0)
    if ratio_gasto >= 4.5 or (monto_val >= 550 and ratio_gasto >= 3.5):
        score = min(100.0, score + 35.0)
    elif ratio_gasto >= 3.0 or monto_val >= 350:
        score = min(100.0, score + 20.0)
    elif ratio_gasto >= 1.8 or monto_val > 200:
        score = min(100.0, score + 12.0)

    score = round(min(100.0, max(0.0, score)), 1)
    is_blocked = score >= 70.0

    if score >= 70.0:
        risk_level = "CRÍTICO"
        decision = "DESAFIO_BIOMETRICO"
        badge_color = "bg-red-500/10 text-red-600 border-red-500/20"
    elif score >= 35.0:
        risk_level = "MEDIO"
        decision = "APROBADO_CON_ALERTA"
        badge_color = "bg-amber-500/10 text-amber-600 border-amber-500/20"
    else:
        risk_level = "BAJO"
        decision = "APROBADO"
        badge_color = "bg-emerald-500/10 text-emerald-600 border-emerald-500/20"

    monto_imp = round(feature_importances_map.get("monto", 0.35) * 100, 1)
    madrugada_imp = round(feature_importances_map.get("es_madrugada", 0.30) * 100, 1)
    contacto_imp = round(feature_importances_map.get("es_contacto_nuevo", 0.20) * 100, 1)
    ubicacion_imp = round(feature_importances_map.get("es_ubicacion_inusual", 0.15) * 100, 1)

    # -----------------------------------------------------------------------
    # EXPLICABILIDAD LOCAL POR TRANSACCIÓN (Desglose Dinámico de Factores)
    # -----------------------------------------------------------------------
    factors = [
        FactorItem(
            id="base",
            name="Riesgo Estadístico Base",
            description="Margen mínimo de incertidumbre del modelo predictivo",
            weight=5.0,
            applied=True,
            category="baseline",
            severity="low"
        ),
        FactorItem(
            id="amount",
            name="Monto Crítico Anómalo" if ratio_gasto >= 4.5 else ("Monto Inusual" if ratio_gasto >= 3.0 else ("Monto Elevado" if (monto_val > 200 or ratio_gasto >= 1.8) else "Monto en Rango Ordinario")),
            description=f"S/ {monto_val:.2f} es {ratio_gasto:.1f}x superior al promedio habitual (S/ {monto_promedio_historico:.2f})" if (monto_val > 200 or ratio_gasto >= 1.8) else f"S/ {monto_val:.2f} dentro del comportamiento financiero habitual (promedio S/ {monto_promedio_historico:.2f})",
            weight=35.0 if ratio_gasto >= 4.5 else (20.0 if ratio_gasto >= 3.0 else (monto_imp if (monto_val > 200 or ratio_gasto >= 1.8) else 0.0)),
            applied=(monto_val > 200 or ratio_gasto >= 1.8),
            category="amount",
            severity="critical" if ratio_gasto >= 4.5 else ("high" if ratio_gasto >= 3.0 else ("medium" if (monto_val > 200 or ratio_gasto >= 1.8) else "low"))
        ),
        FactorItem(
            id="velocity",
            name="Ráfaga de Frecuencia Inusual (Velocity Attack)" if velocity_count_15m >= 2 else "Frecuencia Transaccional Ordinaria",
            description=f"Alerta: Se detectaron {velocity_count_15m + 1} transferencias en los últimos 15 min (Patrón sospechoso de hormigueo)" if velocity_count_15m >= 2 else "Intervalo de tiempo seguro entre transferencias",
            weight=28.0 if velocity_count_15m >= 2 else 0.0,
            applied=velocity_count_15m >= 2,
            category="velocity",
            severity="critical" if velocity_count_15m >= 3 else ("high" if velocity_count_15m == 2 else "low")
        ),
        FactorItem(
            id="location",
            name="Anomalía de Viaje Imposible (Impossible Travel)" if impossible_travel else ("Geolocalización Inusual / IP Remota" if es_ubicacion == 1 else "Geolocalización Habitual"),
            description=impossible_travel_detail if impossible_travel else ("Conexión detectada fuera del nodo habitual o mediante proxy/VPN" if es_ubicacion == 1 else "Nodo de conexión coincide con el patrón de residencia habitual"),
            weight=35.0 if impossible_travel else (ubicacion_imp if es_ubicacion == 1 else 0.0),
            applied=impossible_travel or (es_ubicacion == 1),
            category="location",
            severity="critical" if impossible_travel else ("high" if es_ubicacion == 1 else "low")
        ),
        FactorItem(
            id="time",
            name="Horario Nocturno Atípico" if es_madrugada == 1 else "Horario Diurno Convencional",
            description=f"Transacción emitida en horario de alto riesgo ({hour_int:02d}:00)" if es_madrugada == 1 else f"Operación en ventana diurna habitual ({hour_int:02d}:00)",
            weight=madrugada_imp if es_madrugada == 1 else 0.0,
            applied=es_madrugada == 1,
            category="time",
            severity="critical" if es_madrugada == 1 else "low"
        ),
        FactorItem(
            id="contact",
            name="Destinatario No Registrado" if es_contacto == 1 else "Contacto Frecuente Verificado",
            description="Primera interacción financiera con esta línea celular" if es_contacto == 1 else "Destinatario registrado en la red de confianza del usuario",
            weight=contacto_imp if es_contacto == 1 else 0.0,
            applied=es_contacto == 1,
            category="contact",
            severity="medium" if es_contacto == 1 else "low"
        )
    ]

    active_anomalies = [f for f in factors if f.applied and f.id != "base"]
    elapsed_ms = round((datetime.now() - start_time).total_seconds() * 1000, 2)

    # Conteo de votos de los 120 árboles del ensamble Scikit-Learn
    try:
        tree_preds = [int(est.predict(input_data.values)[0]) for est in rf_model.estimators_]
        votos_fraude = sum(tree_preds)
        votos_legitimo = len(tree_preds) - votos_fraude
        pct_fraude = round((votos_fraude / len(tree_preds)) * 100, 1)
    except Exception:
        votos_fraude = int(round(prob_fraud * 120))
        votos_legitimo = 120 - votos_fraude
        pct_fraude = round(prob_fraud * 100, 1)

    # Registro en consola para verificación en vivo durante sustentación
    print(f"\n" + "="*70)
    print(f"🌲 [GUARDIANPAY AI] INFERENCIA RANDOM FOREST ({len(rf_model.estimators_)} ÁRBOLES DE DECISIÓN)")
    print(f"   • Entradas ML: Monto=S/{monto_val:.2f} | Hora={hour_int:02d}:00 | Madrugada={es_madrugada} | ContactoNuevo={es_contacto}")
    print(f"   • Votación de Ensamble Scikit-Learn (predict_proba):")
    print(f"     ├── [1] Votos de FRAUDE:   {votos_fraude:3d} / {len(rf_model.estimators_)} árboles ({pct_fraude}%)")
    print(f"     └── [0] Votos de LEGÍTIMO: {votos_legitimo:3d} / {len(rf_model.estimators_)} árboles ({100.0 - pct_fraude:.1f}%)")
    print(f"   • Probabilidad Base Scikit-Learn: P(Fraude) = {prob_fraud:.4f} -> {base_score}/100")
    print(f"   • Score Final Ponderado (MySQL + ML): {score}/100 -> {risk_level} ({decision})")
    print(f"   • Tiempo de Inferencia CPU: {elapsed_ms} ms")
    print("="*70 + "\n")

    return PredictionResponse(
        rawScore=score,
        score=score,
        isBlocked=is_blocked,
        riskLevel=risk_level,
        decision=decision,
        badgeColor=badge_color,
        factors=factors,
        activeAnomalies=active_anomalies,
        evaluatedAt=datetime.now().strftime("%I:%M:%S %p"),
        modelConfidence=f"{round(metadata.get('roc_auc_score', 0.82) * 100, 1)}%",
        modelVersion=f"GuardianShield-v{metadata.get('version', '2.0.0')}-RF",
        executionTimeMs=elapsed_ms
    )


# ---------------------------------------------------------------------------
# Endpoints de Salud y Metadatos
# ---------------------------------------------------------------------------
@app.get("/")
def root():
    return {
        "service": "GuardianPay AI Banking Microservice",
        "status": "online",
        "database": "MySQL (guardianpay_db)",
        "model_loaded": rf_model is not None,
        "docs_url": "/docs"
    }


@app.get("/health")
@app.get("/api/v1/health")
def health_check(db: Session = Depends(get_db)):
    user_count = db.query(User).count()
    tx_count = db.query(Transaction).count()
    return {
        "status": "healthy" if rf_model is not None else "degraded",
        "database": "connected",
        "total_users": user_count,
        "total_transactions": tx_count,
        "model_version": metadata.get("version", "2.0.0"),
        "roc_auc_score": metadata.get("roc_auc_score", 0.82),
        "timestamp": datetime.now().isoformat()
    }


# ---------------------------------------------------------------------------
# Endpoints de Autenticación y Usuarios (MySQL)
# ---------------------------------------------------------------------------
@app.post("/api/v1/auth/login")
def login_user(payload: LoginRequest, db: Session = Depends(get_db)):
    """Inicia sesión validando credenciales contra MySQL de forma segura."""
    user = db.query(User).filter(User.phone == payload.phone).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado con ese teléfono.")
    if not verify_pin(payload.pin, user.pin):
        raise HTTPException(status_code=401, detail="PIN de seguridad incorrecto.")

    # Si el PIN estaba en texto plano, auto-migrarlo a PBKDF2 hash seguro
    if not user.pin.startswith("pbkdf2:"):
        user.pin = hash_pin(payload.pin)
        db.commit()

    # Obtener historial de transacciones (enviadas o recibidas) con signo según corresponda
    txs = db.query(Transaction).filter(
        (Transaction.sender_id == user.id) | (Transaction.receiver_id == user.id)
    ).order_by(Transaction.id.desc()).limit(20).all()

    # Calcular promedio histórico de envíos del usuario
    all_sent = db.query(Transaction.amount).filter(
        Transaction.sender_id == user.id,
        Transaction.status == "COMPLETADO"
    ).all()
    user_avg = round(sum(t[0] for t in all_sent) / len(all_sent), 2) if all_sent else 80.0

    # Obtener contactos frecuentes del usuario
    contacts = db.query(ContactoFrecuente).filter(ContactoFrecuente.user_id == user.id).all()

    user_dict = user.to_dict()
    user_dict["avg_monto"] = user_avg

    return {
        "success": True,
        "user": user_dict,
        "transactions": [t.to_dict(current_user_id=user.id) for t in txs],
        "frequent_contacts": [c.to_dict() for c in contacts]
    }


@app.post("/api/v1/auth/register")
def register_user(payload: RegisterRequest, db: Session = Depends(get_db)):
    """Registra un nuevo usuario en MySQL con PIN cifrado."""
    # Verificar unicidad de DNI y teléfono
    if db.query(User).filter(User.dni == payload.dni).first():
        raise HTTPException(status_code=400, detail="Este DNI ya está registrado en GuardianPay.")
    if db.query(User).filter(User.phone == payload.phone).first():
        raise HTTPException(status_code=400, detail="Este teléfono ya tiene una cuenta activa.")

    # Generar número de cuenta aleatorio
    account_num = f"193-{random.randint(100000, 999999)}-0-{random.randint(10, 99)}"
    
    # Iniciales para avatar
    parts = payload.name.strip().split()
    avatar = (parts[0][0] + (parts[1][0] if len(parts) > 1 else parts[0][1])).upper()

    has_face = bool(payload.embedding and len(payload.embedding) >= 64)
    new_user = User(
        dni=payload.dni,
        name=payload.name,
        phone=payload.phone,
        pin=hash_pin(payload.pin),
        birth_date=payload.birth_date,
        email=payload.email,
        balance=payload.initial_balance or 500.0,
        account_number=account_num,
        avatar=avatar,
        embedding_facial=json.dumps(payload.embedding) if has_face else None,
        biometria_activa=has_face,
        fecha_enrolamiento=datetime.utcnow() if has_face else None
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return {
        "success": True,
        "message": "Usuario registrado exitosamente.",
        "user": new_user.to_dict(),
        "transactions": []
    }


@app.put("/api/v1/auth/profile")
@app.put("/api/v1/users/profile")
def update_user_profile(payload: UpdateProfileRequest, db: Session = Depends(get_db)):
    """Actualiza nombre, correo electrónico de alertas y fecha de nacimiento en MySQL."""
    user = db.query(User).filter(User.phone == payload.phone.strip()).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")

    clean_name = " ".join(payload.name.strip().split())
    if len(clean_name) < 3:
        raise HTTPException(status_code=400, detail="El nombre debe tener al menos 3 caracteres.")

    clean_email = (payload.email or "").strip()
    if clean_email and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean_email):
        raise HTTPException(status_code=400, detail="Ingresa un correo electrónico válido.")

    name_parts = [p for p in clean_name.split(" ") if p]
    avatar = (name_parts[0][0] + name_parts[1][0]).upper() if len(name_parts) >= 2 else clean_name[:2].upper()

    user.name = clean_name
    user.avatar = avatar
    user.email = clean_email
    if payload.birth_date is not None and payload.birth_date.strip():
        user.birth_date = payload.birth_date.strip()

    db.commit()
    db.refresh(user)

    return {
        "success": True,
        "message": "Perfil actualizado correctamente.",
        "user": user.to_dict()
    }


@app.get("/api/v1/users/lookup")
@app.get("/api/v1/usuarios/lookup")
def lookup_recipient(
    phone: str = Query(..., min_length=9, max_length=9),
    sender_phone: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """
    Búsqueda en tiempo real del titular por número de teléfono (estilo Yape).
    Si no existe en la base de datos, impide la transferencia.
    Calcula si es contacto frecuente con base en el historial (>= 3 transferencias o enlace explícito).
    """
    recipient = db.query(User).filter(User.phone == phone.strip()).first()
    if not recipient:
        return {
            "exists": False,
            "message": "Destinatario no registrado en GuardianPay"
        }
    
    # Enmascarar DNI para privacidad
    masked_dni = f"{recipient.dni[:2]}***{recipient.dni[-2:]}" if len(recipient.dni) == 8 else recipient.dni

    # Evaluar historial de confianza con el emisor
    transfers_count = 0
    is_frequent = False
    if sender_phone:
        sender = db.query(User).filter(User.phone == sender_phone.strip()).first()
        if sender and sender.id != recipient.id:
            transfers_count = db.query(Transaction).filter(
                Transaction.sender_id == sender.id,
                Transaction.receiver_id == recipient.id,
                Transaction.status == "COMPLETADO"
            ).count()
            has_frequent_link = db.query(ContactoFrecuente).filter(
                ContactoFrecuente.user_id == sender.id,
                ContactoFrecuente.contact_user_id == recipient.id
            ).first()
            # Regla bancaria estricta: Se requiere mínimo 3 transferencias completadas o estar en favoritos explícitos
            is_frequent = (transfers_count >= 3) or (
                has_frequent_link is not None and (
                    has_frequent_link.es_favorito or has_frequent_link.contador_transferencias >= 3
                )
            )

    return {
        "exists": True,
        "user": {
            "id": recipient.id,
            "name": recipient.name,
            "phone": recipient.phone,
            "dni": masked_dni,
            "avatar": recipient.avatar,
            "is_frequent": is_frequent,
            "transfers_count": transfers_count
        }
    }


# ---------------------------------------------------------------------------
# Endpoints de Transferencia y Machine Learning
# ---------------------------------------------------------------------------
@app.post("/api/v1/predict", response_model=PredictionResponse)
def predict_fraud_endpoint(tx: TransactionRequest):
    """Endpoint directo de inferencia predictiva independiente."""
    hour_int = parse_hour(tx.hora)
    es_madrugada = tx.es_madrugada if tx.es_madrugada is not None else (1 if 0 <= hour_int <= 5 else 0)
    
    return compute_ai_risk(
        monto_val=float(tx.monto),
        hour_int=hour_int,
        es_madrugada=es_madrugada,
        es_contacto=1 if int(tx.es_contacto_nuevo or 0) == 1 else 0,
        es_ubicacion=1 if int(tx.es_ubicacion_inusual or 0) == 1 else 0,
        saldo_val=float(tx.saldo_previo or 1500.0),
        intentos_val=int(tx.intentos_fallidos or 0)
    )


@app.get("/api/v1/geo/current")
def get_current_geo(request: Request):
    """
    Detecta la IP real del cliente (X-Forwarded-For o host)
    y consulta GeoIP con timeout <= 0.8s y caché en memoria.
    """
    client_ip = extract_client_ip(request)
    geo_data = resolve_ip_geolocation(client_ip)
    return {
        "success": True,
        "client_ip": client_ip,
        "geo": geo_data
    }


@app.post("/api/v1/transfer")
@app.post("/api/v1/transferir")
@app.post("/api/v1/transferencias")
def execute_transfer(
    payload: TransferExecutionRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Transferencia bancaria atómica entre dos usuarios registrados en MySQL.
    1. Verifica existencia de emisor y receptor en MySQL.
    2. Consulta historial transaccional en la DB para determinar si es contacto frecuente.
    3. Evalúa el riesgo con el modelo Random Forest.
    4. Si hay riesgo crítico (>= 70%) y no se forzó aprobación, interrumpe y exige biometría.
    5. Si se aprueba, descuenta saldo del emisor y abona al receptor atómicamente en MySQL.
    """
    # 1. Buscar emisor
    sender = db.query(User).filter(User.phone == payload.sender_phone.strip()).first()
    if not sender:
        raise HTTPException(status_code=404, detail="Cuenta emisora no encontrada.")

    # 2. Buscar receptor
    recipient = db.query(User).filter(User.phone == payload.recipient_phone.strip()).first()
    if not recipient:
        raise HTTPException(
            status_code=400,
            detail="El número de destino no está registrado en GuardianPay. No se puede transferir dinero a cuentas inexistentes."
        )

    if sender.id == recipient.id:
        raise HTTPException(status_code=400, detail="No puedes transferirte dinero a ti mismo.")

    # 2.1 Validar si la cuenta está congelada (3 transacciones bloqueadas por biometría)
    if sender.cuenta_bloqueada:
        if sender.bloqueada_hasta and datetime.utcnow() < sender.bloqueada_hasta:
            horas_restantes = round((sender.bloqueada_hasta - datetime.utcnow()).total_seconds() / 3600, 1)
            raise HTTPException(
                status_code=403,
                detail=f"Cuenta congelada por 24 horas debido a 3 fallos biométricos de seguridad. Desbloqueo en aprox. {horas_restantes} horas (o usa el botón de pruebas 'Desbloquear Cuenta')."
            )
        else:
            # Ventana de 24 horas cumplida: descongelar automáticamente
            sender.cuenta_bloqueada = False
            sender.bloqueada_hasta = None
            sender.bloqueos_transaccion_consecutivos = 0
            sender.intentos_fallidos_biometria = 0
            db.commit()

    # 3. Validar saldo suficiente
    if sender.balance < payload.amount:
        raise HTTPException(
            status_code=400,
            detail=f"Saldo insuficiente. Saldo disponible: S/ {sender.balance:.2f}"
        )

    # 4. Consultar historial de transferencias, contactos frecuentes y variables de velocidad en MySQL
    now_utc = datetime.utcnow()
    fifteen_min_ago = now_utc - timedelta(minutes=15)

    # 4.1 Frecuencia reciente en 15 min (Velocity Burst / Ataque Hormiga)
    recent_15m_tx = db.query(Transaction).filter(
        Transaction.sender_id == sender.id,
        Transaction.created_at >= fifteen_min_ago,
        Transaction.status == "COMPLETADO"
    ).all()
    velocity_count_15m = 0 if payload.ignore_velocity else len(recent_15m_tx)

    # 4.2 Promedio histórico de montos del usuario
    all_past_tx = db.query(Transaction).filter(
        Transaction.sender_id == sender.id,
        Transaction.status == "COMPLETADO"
    ).all()
    avg_monto = (sum(t.amount for t in all_past_tx) / len(all_past_tx)) if all_past_tx else 80.0

    # Última transacción del emisor (para comparar ubicación previa)
    last_tx = db.query(Transaction).filter(
        Transaction.sender_id == sender.id,
        Transaction.status == "COMPLETADO"
    ).order_by(Transaction.id.desc()).first()

    # 4.3 Detección Cinemática de "Viaje Imposible" con Haversine real (Incremento 3)
    client_ip = (payload.client_ip or "").strip() or extract_client_ip(request)

    if payload.latitude is not None and payload.longitude is not None:
        curr_lat = float(payload.latitude)
        curr_lng = float(payload.longitude)
        curr_loc_name = payload.location or "Ubicación Actual"
    else:
        resolved_geo = resolve_ip_geolocation(client_ip)
        if resolved_geo and not resolved_geo.get("is_local"):
            curr_lat = float(resolved_geo["lat"])
            curr_lng = float(resolved_geo["lng"])
            curr_loc_name = resolved_geo.get("city") or payload.location
        else:
            curr_lat, curr_lng, curr_loc_name = resolve_coordinates_for_location_string(payload.location)

    impossible_travel = False
    travel_detail = ""
    travel_data = None

    has_demo_delta = payload.simulated_delta_minutes is not None and float(payload.simulated_delta_minutes) > 0
    if (last_tx and last_tx.created_at) or has_demo_delta:
        if last_tx and last_tx.created_at:
            prev_lat = getattr(last_tx, "latitude", None)
            prev_lng = getattr(last_tx, "longitude", None)
            if prev_lat is None or prev_lng is None:
                prev_lat, prev_lng, _ = resolve_coordinates_for_location_string(last_tx.location_str)
            prev_origin_name = last_tx.location_str or "Arequipa Centro"
            effective_prev_time = (
                now_utc - timedelta(minutes=float(payload.simulated_delta_minutes))
                if has_demo_delta
                else last_tx.created_at
            )
        else:
            prev_lat = DEFAULT_BASE_GEO["lat"]
            prev_lng = DEFAULT_BASE_GEO["lng"]
            prev_origin_name = "Arequipa Centro"
            effective_prev_time = now_utc - timedelta(minutes=float(payload.simulated_delta_minutes))

        travel_data = evaluate_impossible_travel(
            prev_lat=prev_lat,
            prev_lng=prev_lng,
            prev_time=effective_prev_time,
            curr_lat=curr_lat,
            curr_lng=curr_lng,
            curr_time=now_utc,
            origin_name=prev_origin_name,
            dest_name=curr_loc_name,
            is_gps=bool(payload.is_gps)
        )

        if travel_data["impossible_travel"]:
            impossible_travel = True
            travel_detail = travel_data["detail"]

    # 4.4 Contacto frecuente
    previous_transfers_count = db.query(Transaction).filter(
        Transaction.sender_id == sender.id,
        Transaction.receiver_id == recipient.id,
        Transaction.status == "COMPLETADO"
    ).count()

    has_frequent_link = db.query(ContactoFrecuente).filter(
        ContactoFrecuente.user_id == sender.id,
        ContactoFrecuente.contact_user_id == recipient.id
    ).first()

    # Buena práctica bancaria: Se requiere al menos 3 transferencias previas o estar en favoritos explícitos
    is_frequent = (previous_transfers_count >= 3) or (
        has_frequent_link is not None and (
            has_frequent_link.es_favorito or has_frequent_link.contador_transferencias >= 3
        )
    )
    hour_int = parse_hour(payload.hora)
    es_madrugada = 1 if (0 <= hour_int <= 5) else 0
    es_ubicacion = 1 if ("Inusual" in payload.location or "Extranjera" in payload.location or impossible_travel) else 0

    # 5. Evaluación matemática con Random Forest + Reglas Situacionales (Velocity / Viaje Imposible)
    risk_eval = compute_ai_risk(
        monto_val=payload.amount,
        hour_int=hour_int,
        es_madrugada=es_madrugada,
        es_contacto=0 if is_frequent else 1,
        es_ubicacion=es_ubicacion,
        saldo_val=sender.balance,
        intentos_val=0,
        velocity_count_15m=velocity_count_15m,
        impossible_travel=impossible_travel,
        impossible_travel_detail=travel_detail,
        monto_promedio_historico=avg_monto
    )

    # 6. Intercepción por fraude si es crítico y no viene con validación biométrica forzada
    if risk_eval.isBlocked and not payload.force_approve:
        # Registrar auditoría de intercepción en MySQL (Desafío biométrico pendiente)
        try:
            blocked_audit = AuditoriaIA(
                user_id=sender.id,
                operation_code=f"RETO-BIO-{int(datetime.utcnow().timestamp())}",
                monto_evaluado=payload.amount,
                hora_transaccion=payload.hora,
                es_madrugada=es_madrugada,
                es_contacto_nuevo=0 if is_frequent else 1,
                es_ubicacion_inusual=es_ubicacion,
                score_obtenido=risk_eval.score,
                nivel_riesgo=risk_eval.riskLevel,
                decision_ia=risk_eval.decision,
                tiempo_inferencia_ms=risk_eval.executionTimeMs
            )
            db.add(blocked_audit)
            db.commit()
        except Exception:
            db.rollback()

        # Enviar Correo 2: Alerta urgente + Magic Link en segundo plano
        if sender.email:
            anomalies_desc = [a.description for a in risk_eval.activeAnomalies] if hasattr(risk_eval, 'activeAnomalies') else []
            background_tasks.add_task(
                send_fraud_alert_email,
                to_email=sender.email,
                phone=sender.phone,
                amount=payload.amount,
                hora=payload.hora,
                location=payload.location,
                reasons=anomalies_desc
            )

        return {
            "success": False,
            "is_blocked": True,
            "decision": "DESAFIO_BIOMETRICO",
            "message": "Operación interceptada por sospecha de fraude bancario.",
            "risk_result": risk_eval.dict(),
            "impossible_travel_data": travel_data,
            "recipient": {
                "name": recipient.name,
                "phone": recipient.phone
            }
        }

    # 7. Ejecutar transferencia atómica en MySQL (Débito y Crédito)
    try:
        sender.balance -= payload.amount
        recipient.balance += payload.amount

        random_code = f"OP-{random.randint(10000000, 99999999)}"
        new_tx = Transaction(
            operation_code=random_code,
            sender_id=sender.id,
            receiver_id=recipient.id,
            amount=payload.amount,
            time_str=payload.hora,
            location_str=payload.location,
            latitude=curr_lat,
            longitude=curr_lng,
            ip_address=client_ip,
            is_frequent_contact=is_frequent,
            risk_score=risk_eval.score,
            risk_level=risk_eval.riskLevel,
            decision=risk_eval.decision,
            status="COMPLETADO"
        )

        db.add(new_tx)

        # 8. Registrar en tabla 'auditoria_ia'
        final_decision = "APROBADO_BIOMETRIA" if payload.force_approve else risk_eval.decision
        audit_entry = AuditoriaIA(
            user_id=sender.id,
            operation_code=random_code,
            monto_evaluado=payload.amount,
            hora_transaccion=payload.hora,
            es_madrugada=es_madrugada,
            es_contacto_nuevo=0 if is_frequent else 1,
            es_ubicacion_inusual=es_ubicacion,
            score_obtenido=risk_eval.score,
            nivel_riesgo=risk_eval.riskLevel,
            decision_ia=final_decision,
            tiempo_inferencia_ms=risk_eval.executionTimeMs
        )
        db.add(audit_entry)

        # 9. Actualizar o insertar en tabla 'contactos_frecuentes'
        cf = db.query(ContactoFrecuente).filter(
            ContactoFrecuente.user_id == sender.id,
            ContactoFrecuente.contact_user_id == recipient.id
        ).first()
        if cf:
            cf.contador_transferencias += 1
        else:
            db.add(ContactoFrecuente(
                user_id=sender.id,
                contact_user_id=recipient.id,
                alias=recipient.name,
                contador_transferencias=1,
                es_favorito=False
            ))

        db.commit()
        db.refresh(new_tx)
        db.refresh(sender)

        print(f"🏦 [MYSQL TRANSACTION] {random_code} registrada exitosamente en tabla 'transferencias':")
        print(f"   • Emisor: {sender.name} ({sender.phone}) | Nuevo saldo: S/ {sender.balance:.2f}")
        print(f"   • Receptor: {recipient.name} ({recipient.phone}) | Nuevo saldo: S/ {recipient.balance:.2f}")
        print(f"   • Registrado en 'auditoria_ia' y 'contactos_frecuentes' | Score: {risk_eval.score}/100\n")

        # Enviar Correo 1: Comprobante digital de transferencia exitosa en segundo plano
        if sender.email:
            background_tasks.add_task(
                send_transfer_receipt,
                to_email=sender.email,
                recipient_name=recipient.name,
                amount=payload.amount,
                op_code=random_code,
                hora=payload.hora
            )

        return {
            "success": True,
            "is_blocked": False,
            "message": "Transferencia realizada con éxito.",
            "transaction": new_tx.to_dict(current_user_id=sender.id),
            "sender_new_balance": round(sender.balance, 2),
            "risk_result": risk_eval.dict(),
            "impossible_travel_data": travel_data
        }
    except Exception as err:
        db.rollback()
        raise HTTPException(status_code=500, detail="No se pudo procesar la transacción. Intente nuevamente.")


# ---------------------------------------------------------------------------
# Endpoints de Auditoría IA y Contactos Frecuentes (MySQL)
# ---------------------------------------------------------------------------
@app.get("/api/v1/dashboard/stats")
def get_dashboard_stats(db: Session = Depends(get_db)):
    """
    Calcula agregaciones estadísticas de auditoría IA para el Dashboard de Ciberseguridad.
    Retorna métricas clave (KPIs), ranking de factores de riesgo y últimas auditorías.
    """
    total_evaluaciones = db.query(AuditoriaIA).count()
    if total_evaluaciones == 0:
        return {
            "resumen": {
                "total_operaciones": 0,
                "operaciones_aprobadas": 0,
                "transacciones_interceptadas": 0,
                "tasa_fraude_pct": 0.0,
                "latencia_promedio_ms": 0.0
            },
            "ranking_variables_fraude": [],
            "variable_mas_critica": "Sin datos aún",
            "ultimas_auditorias": [],
            "mensaje": "Sin datos aún"
        }

    # Conteo por nivel de decisión (Intercepción real: DESAFIO_BIOMETRICO, TRANSACCION_BLOQUEADA_BIOMETRIA o CONGELAMIENTO_POR_EMAIL)
    bloqueados = db.query(AuditoriaIA).filter(
        (AuditoriaIA.decision_ia.in_(["DESAFIO_BIOMETRICO", "TRANSACCION_BLOQUEADA_BIOMETRIA", "CONGELAMIENTO_POR_EMAIL"])) |
        ((AuditoriaIA.score_obtenido >= 70.0) & (AuditoriaIA.decision_ia != "APROBADO_BIOMETRIA"))
    ).count()
    
    aprobados = total_evaluaciones - bloqueados
    tasa_fraude = round((bloqueados / total_evaluaciones) * 100, 2)

    # Conteo de variables detonantes en transacciones interceptadas
    fraudes = db.query(AuditoriaIA).filter(
        (AuditoriaIA.decision_ia.in_(["DESAFIO_BIOMETRICO", "TRANSACCION_BLOQUEADA_BIOMETRIA", "CONGELAMIENTO_POR_EMAIL"])) |
        ((AuditoriaIA.score_obtenido >= 70.0) & (AuditoriaIA.decision_ia != "APROBADO_BIOMETRIA"))
    ).all()
    
    conteo_madrugada = sum(1 for f in fraudes if f.es_madrugada == 1)
    conteo_contacto = sum(1 for f in fraudes if f.es_contacto_nuevo == 1)
    conteo_ubicacion = sum(1 for f in fraudes if f.es_ubicacion_inusual == 1)
    conteo_monto_alto = sum(1 for f in fraudes if f.monto_evaluado > 200.0)

    # Ranking de variables más incidentes
    denominador = max(bloqueados, 1)
    variables_ranking = [
        {
            "id": "madrugada",
            "variable": "Horario Nocturno (Madrugada)",
            "descripcion": "Operaciones entre 00:00 y 05:00 AM",
            "casos": conteo_madrugada,
            "porcentaje": round((conteo_madrugada / denominador) * 100, 1)
        },
        {
            "id": "contacto",
            "variable": "Destinatario No Registrado",
            "descripcion": "Transferencias a números sin historial previo",
            "casos": conteo_contacto,
            "porcentaje": round((conteo_contacto / denominador) * 100, 1)
        },
        {
            "id": "monto",
            "variable": "Monto Crítico / Inusual",
            "descripcion": "Importes que superan el promedio del usuario o umbral bancario",
            "casos": conteo_monto_alto,
            "porcentaje": round((conteo_monto_alto / denominador) * 100, 1)
        },
        {
            "id": "ubicacion",
            "variable": "Geolocalización Anómala / IP",
            "descripcion": "Conexiones fuera de la zona habitual de Arequipa",
            "casos": conteo_ubicacion,
            "porcentaje": round((conteo_ubicacion / denominador) * 100, 1)
        }
    ]
    # Ordenar de mayor a menor incidencia
    variables_ranking.sort(key=lambda x: x["casos"], reverse=True)

    # Latencia promedio del modelo (tiempo de inferencia en ms)
    avg_latency = db.query(func.avg(AuditoriaIA.tiempo_inferencia_ms)).scalar() or 0.0

    # Variable más crítica
    var_mas_critica = variables_ranking[0]["variable"] if (variables_ranking and variables_ranking[0]["casos"] > 0) else "Ningún factor crítico predominante"

    # Últimas 10 auditorías para la tabla de supervisión en vivo
    ultimas = db.query(AuditoriaIA).order_by(AuditoriaIA.id.desc()).limit(10).all()
    ultimas_data = []
    for a in ultimas:
        u_dict = a.to_dict()
        u_dict["userName"] = a.user.name if a.user else "Usuario"
        u_dict["userPhone"] = a.user.phone if a.user else ""
        user_avg = float(a.user.avg_monto) if (a.user and hasattr(a.user, 'avg_monto') and a.user.avg_monto) else 80.0
        monto_float = float(a.monto_evaluado or 0.0)
        u_dict["esMontoElevado"] = (monto_float > 200.0) or (monto_float >= (user_avg * 1.8) and monto_float > 50.0)
        u_dict["esMadrugada"] = bool(a.es_madrugada)
        u_dict["esContactoNuevo"] = bool(a.es_contacto_nuevo)
        u_dict["esUbicacionInusual"] = bool(a.es_ubicacion_inusual)
        ultimas_data.append(u_dict)

    return {
        "resumen": {
            "total_operaciones": total_evaluaciones,
            "operaciones_aprobadas": aprobados,
            "transacciones_interceptadas": bloqueados,
            "tasa_fraude_pct": tasa_fraude,
            "latencia_promedio_ms": round(float(avg_latency), 2)
        },
        "modelo": metadata,
        "ranking_variables_fraude": variables_ranking,
        "variable_mas_critica": var_mas_critica,
        "ultimas_auditorias": ultimas_data
    }


@app.get("/api/v1/auditoria")
def get_audit_logs(limit: int = 15, db: Session = Depends(get_db)):
    """Retorna los registros de auditoría de inferencia del modelo de Machine Learning."""
    logs = db.query(AuditoriaIA).order_by(AuditoriaIA.id.desc()).limit(limit).all()
    return {
        "total": len(logs),
        "logs": [l.to_dict() for l in logs]
    }


@app.get("/api/v1/contactos")
def get_user_contacts(phone: str, db: Session = Depends(get_db)):
    """Retorna la lista de contactos frecuentes para un usuario dado."""
    user = db.query(User).filter(User.phone == phone.strip()).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    
    contacts = db.query(ContactoFrecuente).filter(ContactoFrecuente.user_id == user.id).all()
    return {
        "user": user.name,
        "contacts": [c.to_dict() for c in contacts]
    }


# ---------------------------------------------------------------------------
# Módulo de Ciberseguridad: Biometría Facial 3D y Embeddings (Google MediaPipe)
# ---------------------------------------------------------------------------
def compute_cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    """
    Calcula la Similitud del Coseno entre dos vectores biométricos.
    Fórmula: cos(theta) = (A . B) / (||A||_2 * ||B||_2)
    Retorna un valor acotado en el rango [0.0, 1.0].
    """
    try:
        a = np.array(vec_a, dtype=np.float64)
        b = np.array(vec_b, dtype=np.float64)
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        cos_sim = np.dot(a, b) / (norm_a * norm_b)
        return float(max(0.0, min(1.0, cos_sim)))
    except Exception as e:
        print(f"[WARN] Error al calcular similitud de coseno: {e}")
        return 0.0


@app.post("/api/v1/biometria/enrolar")
@app.post("/api/v1/auth/enroll-face")
def enroll_facial_biometrics(payload: EnrollBiometricsRequest, db: Session = Depends(get_db)):
    """
    Enrolamiento biométrico 1:1.
    Almacena en MySQL el vector de 128 flotantes extraído por Google MediaPipe.
    Cumple con la Ley 29733: No se almacena imagen gráfica, solo la firma vectorial irreversible.
    """
    user = db.query(User).filter(User.phone == payload.phone.strip()).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado en GuardianPay.")

    if not payload.embedding or len(payload.embedding) < 64:
        raise HTTPException(
            status_code=400,
            detail=f"Vector biométrico inválido. Se requieren al menos 64 dimensiones (recibidas: {len(payload.embedding) if payload.embedding else 0})."
        )

    try:
        # Serialización segura a JSON string
        user.embedding_facial = json.dumps([round(float(x), 6) for x in payload.embedding])
        user.biometria_activa = True
        user.fecha_enrolamiento = datetime.utcnow()
        db.commit()
        db.refresh(user)

        print(f"\n[BIOMETRÍA 3D] Rostro enrolado con éxito para: {user.name} ({user.phone})")
        print(f"               Dimensiones almacenadas: {len(payload.embedding)} | Fuente: {payload.source}\n")

        return {
            "success": True,
            "message": f"Biometría facial 3D enrolada exitosamente para {user.name}.",
            "phone": user.phone,
            "dimensions": len(payload.embedding),
            "enrolled_at": user.fecha_enrolamiento.strftime("%Y-%m-%d %H:%M:%S") if user.fecha_enrolamiento else None,
            "vector_preview": [round(float(x), 4) for x in payload.embedding[:4]],
            "biometria_activa": True
        }
    except Exception as err:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al persistir el vector biométrico: {str(err)}")


@app.post("/api/v1/biometria/verificar")
@app.post("/api/v1/auth/verify-face")
def verify_facial_biometrics(
    payload: VerifyBiometricsRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Verificación biométrica en vivo ante intercepción de fraude (Step-Up 2FA).
    Compara el vector en vivo frente a la WebCam contra el vector enrolado en MySQL.
    """
    user = db.query(User).filter(User.phone == payload.phone.strip()).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")

    if not user.embedding_facial or not user.biometria_activa:
        raise HTTPException(
            status_code=400,
            detail="El usuario no tiene una biometría facial registrada. Debe realizar el enrolamiento primero."
        )

    try:
        vector_guardado = json.loads(user.embedding_facial)
    except Exception:
        raise HTTPException(status_code=500, detail="Error de lectura del vector biométrico registrado en MySQL.")

    # 0. Validar si la cuenta está previamente congelada por 24 horas
    if user.cuenta_bloqueada:
        if user.bloqueada_hasta and datetime.utcnow() < user.bloqueada_hasta:
            horas_restantes = round((user.bloqueada_hasta - datetime.utcnow()).total_seconds() / 3600, 1)
            return {
                "success": False,
                "verified": False,
                "account_frozen": True,
                "frozen_until": user.bloqueada_hasta.isoformat(),
                "failed_attempts": 3,
                "consecutive_blocked_txs": user.bloqueos_transaccion_consecutivos,
                "similarity": 0.0,
                "similarity_pct": 0.0,
                "message": f"🚨 CUENTA CONGELADA POR 24 HORAS: Se bloquearon 3 transacciones por biometría. Restan aprox. {horas_restantes} horas de bloqueo.",
                "user_name": user.name,
                "phone": user.phone
            }
        else:
            # Ventana de 24 horas completada: descongelar automáticamente
            user.cuenta_bloqueada = False
            user.bloqueada_hasta = None
            user.bloqueos_transaccion_consecutivos = 0
            user.intentos_fallidos_biometria = 0
            db.commit()

    # Cálculo matemático de Similitud del Coseno
    similarity = compute_cosine_similarity(vector_guardado, payload.embedding)
    threshold = float(payload.threshold or 0.85)
    is_verified = bool(similarity >= threshold)

    if similarity >= 0.93:
        match_quality = "EXCELENTE"
    elif similarity >= threshold:
        match_quality = "ALTA_COINCIDENCIA"
    elif similarity >= 0.70:
        match_quality = "DUDOSA_BAJA"
    else:
        match_quality = "RECHAZADA_NO_COINCIDE"

    transaction_blocked = False
    account_frozen = False
    frozen_until = None

    if is_verified:
        # Éxito: Reiniciar los contadores de fallos
        user.intentos_fallidos_biometria = 0
        user.bloqueos_transaccion_consecutivos = 0
        db.commit()
        db.refresh(user)
    else:
        # Fallo de cotejo: Incrementar contador de intentos en la transacción actual
        current_attempts = (user.intentos_fallidos_biometria or 0) + 1
        user.intentos_fallidos_biometria = current_attempts

        if current_attempts >= 3:
            # Regla 1: Al tercer intento fallido, se bloquea la transacción
            transaction_blocked = True
            user.intentos_fallidos_biometria = 0  # Reiniciar contador de intentos para próximas transacciones
            new_consecutive_blocks = (user.bloqueos_transaccion_consecutivos or 0) + 1
            user.bloqueos_transaccion_consecutivos = new_consecutive_blocks

            # Registro de auditoría bancaria de transacción bloqueada por biometría
            monto_bloqueo = float(payload.monto or 0.0)
            blocked_audit = AuditoriaIA(
                user_id=user.id,
                operation_code=f"BLOQ-BIO-{int(datetime.utcnow().timestamp())}",
                monto_evaluado=monto_bloqueo,
                hora_transaccion=datetime.utcnow().strftime("%H:%M"),
                es_madrugada=0,
                es_contacto_nuevo=1,
                es_ubicacion_inusual=1,
                score_obtenido=100.0,
                nivel_riesgo="CRÍTICO",
                decision_ia="TRANSACCION_BLOQUEADA_BIOMETRIA",
                tiempo_inferencia_ms=1.5
            )
            db.add(blocked_audit)

            # Regla 2: Si se acumulan 3 transacciones bloqueadas por biometría -> Congelar 24 horas
            if new_consecutive_blocks >= 3:
                user.cuenta_bloqueada = True
                user.bloqueada_hasta = datetime.utcnow() + timedelta(hours=24)
                account_frozen = True
                frozen_until = user.bloqueada_hasta.isoformat()

            # Enviar Correo 2: Alerta urgente tras 3 fallos biométricos
            if user.email:
                background_tasks.add_task(
                    send_fraud_alert_email,
                    to_email=user.email,
                    phone=user.phone,
                    amount=monto_bloqueo,
                    hora=datetime.utcnow().strftime("%H:%M"),
                    location="Dispositivo Móvil / WebCam",
                    reasons=[
                        "3 intentos fallidos de reconocimiento facial biométrico",
                        "Interrupción preventiva de transferencia por seguridad bancaria"
                    ]
                )

        db.commit()
        db.refresh(user)

    print(f"\n[BIOMETRÍA 3D] Cotejo Facial para {user.name} ({user.phone}):")
    print(f"               Similitud: {similarity * 100:.2f}% | Umbral: {threshold * 100:.2f}% | Veredicto: {'APROBADO' if is_verified else 'RECHAZADO'}")
    if not is_verified:
        print(f"               Intentos Fallidos Tx: {user.intentos_fallidos_biometria}/3 | Tx Bloqueadas Acumuladas: {user.bloqueos_transaccion_consecutivos}/3 | Congelada: {user.cuenta_bloqueada}")

    # Mensaje adaptativo según el nivel de severidad
    if is_verified:
        msg = "Identidad biométrica verificada exitosamente."
    elif account_frozen:
        msg = "🚨 CUENTA CONGELADA POR 24 HORAS: Se acumularon 3 transacciones bloqueadas por fallos biométricos."
    elif transaction_blocked:
        msg = f"Transacción bloqueada: 3 intentos biométricos fallidos (Bloqueos acumulados: {user.bloqueos_transaccion_consecutivos}/3)."
    else:
        msg = f"Rostro no coincide con el titular (Intento {user.intentos_fallidos_biometria} de 3)."

    return {
        "success": True,
        "verified": is_verified,
        "similarity": round(similarity, 4),
        "similarity_pct": round(similarity * 100, 2),
        "threshold": round(threshold * 100, 2),
        "match_quality": match_quality,
        "failed_attempts": user.intentos_fallidos_biometria,
        "transaction_blocked": transaction_blocked,
        "consecutive_blocked_txs": user.bloqueos_transaccion_consecutivos,
        "account_frozen": bool(user.cuenta_bloqueada),
        "frozen_until": frozen_until or (user.bloqueada_hasta.isoformat() if user.bloqueada_hasta else None),
        "message": msg,
        "user_name": user.name,
        "phone": user.phone,
        "stored_enrolled_at": user.fecha_enrolamiento.strftime("%Y-%m-%d %H:%M:%S") if user.fecha_enrolamiento else None,
        "vector_dimensions": len(vector_guardado),
        "vector_preview": [round(x, 4) for x in vector_guardado[:4]]
    }


@app.post("/api/v1/auth/unblock-account/{phone}")
@app.post("/api/v1/biometria/desbloquear/{phone}")
def unblock_user_account(phone: str, db: Session = Depends(get_db)):
    """
    Restaura y desbloquea la cuenta del usuario para propósitos de pruebas y sustentación académica.
    Reinicia los intentos fallidos, bloqueos consecutivos y levanta el congelamiento de 24 horas.
    """
    user = db.query(User).filter(User.phone == phone.strip()).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")

    user.intentos_fallidos_biometria = 0
    user.bloqueos_transaccion_consecutivos = 0
    user.cuenta_bloqueada = False
    user.bloqueada_hasta = None
    db.commit()
    db.refresh(user)

    print(f"\n[SEGURIDAD] Cuenta desbloqueada para pruebas: {user.name} ({user.phone})")

    return {
        "success": True,
        "message": f"Cuenta de {user.name} desbloqueada exitosamente. Intentos biométricos y congelamiento reiniciados a 0.",
        "user": user.to_dict()
    }


@app.get("/api/v1/biometria/estado/{phone}")
@app.get("/api/v1/auth/biometric-status/{phone}")
def get_biometric_status(phone: str, db: Session = Depends(get_db)):
    """Consulta el estado del registro biométrico de un usuario."""
    user = db.query(User).filter(User.phone == phone.strip()).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")

    has_bio = bool(user.biometria_activa and user.embedding_facial)
    return {
        "phone": user.phone,
        "name": user.name,
        "has_biometrics": has_bio,
        "biometria_activa": user.biometria_activa,
        "enrolled_at": user.fecha_enrolamiento.isoformat() if user.fecha_enrolamiento else None
    }


# ==============================================================================
# ENDPOINT DE CONGELAMIENTO DE EMERGENCIA (MAGIC LINK POR CORREO)
# ==============================================================================
@app.get("/api/v1/auth/emergency-freeze", response_class=HTMLResponse)
def emergency_freeze_account(
    token: str = Query(..., description="Token seguro firmado con HMAC-SHA256"),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    db: Session = Depends(get_db)
):
    """
    Magic Link de emergencia enviado por correo electrónico:
    1. Verifica la firma HMAC-SHA256 y la expiración (máx 30 min).
    2. Actualiza en MySQL: cuenta_bloqueada = True y bloqueada_hasta = now + 24h.
    3. Registra el evento en auditoria_ia con decision_ia = CONGELAMIENTO_POR_EMAIL.
    4. Envía el Correo 3 de confirmación en background.
    5. Devuelve una página HTML limpia confirmando el bloqueo preventivo.
    """
    res = verify_freeze_token(token)
    if not res.get("valid"):
        reason = res.get("reason", "Enlace inválido o expirado.")
        html_error = f"""
        <!DOCTYPE html>
        <html>
        <head><meta charset="utf-8"><title>Error de Seguridad - GuardianPay</title></head>
        <body style="font-family: Arial, sans-serif; background: #f8fafc; display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0;">
          <div style="max-width: 450px; background: white; padding: 32px; border-radius: 20px; border: 1px solid #e2e8f0; text-align: center; box-shadow: 0 10px 25px -5px rgba(0,0,0,0.05);">
            <div style="font-size: 48px; margin-bottom: 12px;">⚠️</div>
            <h2 style="color: #0f172a; margin: 0 0 8px 0; font-size: 20px;">Enlace No Válido o Expirado</h2>
            <p style="color: #64748b; font-size: 14px; line-height: 1.5;">{reason}</p>
            <p style="color: #94a3b8; font-size: 12px; margin-top: 20px;">Por seguridad los enlaces de emergencia caducan tras 30 minutos.</p>
          </div>
        </body>
        </html>
        """
        return HTMLResponse(content=html_error, status_code=403)

    phone = res["phone"]
    user = db.query(User).filter(User.phone == phone).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")

    user.cuenta_bloqueada = True
    user.bloqueada_hasta = datetime.utcnow() + timedelta(hours=24)

    try:
        freeze_audit = AuditoriaIA(
            user_id=user.id,
            operation_code=f"FREEZE-{int(datetime.utcnow().timestamp())}",
            monto_evaluado=0.0,
            hora_transaccion=datetime.utcnow().strftime("%H:%M"),
            es_madrugada=0,
            es_contacto_nuevo=0,
            es_ubicacion_inusual=0,
            score_obtenido=100.0,
            nivel_riesgo="CRÍTICO",
            decision_ia="CONGELAMIENTO_POR_EMAIL",
            tiempo_inferencia_ms=1.0
        )
        db.add(freeze_audit)
        db.commit()
        db.refresh(user)
    except Exception as e:
        db.rollback()
        print(f"[ERROR] Error al registrar log de congelamiento: {e}")

    if user.email:
        background_tasks.add_task(send_freeze_confirmation_email, to_email=user.email, phone=user.phone)

    print(f"\n🔒 [EMERGENCY FREEZE] Cuenta de {user.name} ({user.phone}) CONGELADA preventivamente por 24 horas vía Magic Link.")

    html_success = f"""
    <!DOCTYPE html>
    <html>
    <head><meta charset="utf-8"><title>Cuenta Congelada - GuardianPay SOC</title></head>
    <body style="font-family: Arial, sans-serif; background: #0f172a; display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0; padding: 20px; box-sizing: border-box;">
      <div style="max-width: 480px; width: 100%; background: #ffffff; padding: 36px 28px; border-radius: 24px; text-align: center; box-shadow: 0 20px 40px rgba(0,0,0,0.3);">
        <div style="width: 64px; height: 64px; background: #fef2f2; border: 2px solid #ef4444; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; font-size: 28px; margin-bottom: 16px;">
          🔒
        </div>
        <h2 style="color: #0f172a; margin: 0 0 10px 0; font-size: 22px; font-weight: 900;">Cuenta Congelada Preventivamente</h2>
        <p style="color: #475569; font-size: 14px; line-height: 1.6; margin: 0 0 20px 0;">
          Estimado(a) <strong>{user.name}</strong>, tu cuenta vinculada al celular <strong>{user.phone}</strong> ha sido bloqueada temporalmente por <strong>24 horas</strong>.
        </p>
        <div style="background: #f8fafc; border-radius: 14px; padding: 16px; text-align: left; font-size: 13px; color: #334155; margin-bottom: 24px; border: 1px solid #e2e8f0;">
          <div style="display: flex; gap: 8px; margin-bottom: 8px;">
            <span>🛡️</span>
            <span><strong>Fondos Protegidos:</strong> No se permitirán transferencias salientes.</span>
          </div>
          <div style="display: flex; gap: 8px; margin-bottom: 8px;">
            <span>📋</span>
            <span><strong>Auditoría Registrada:</strong> Evento guardado con código <code>CONGELAMIENTO_POR_EMAIL</code>.</span>
          </div>
          <div style="display: flex; gap: 8px;">
            <span>⏳</span>
            <span><strong>Desbloqueo:</strong> Automático en 24 horas o contactando a soporte de GuardianPay.</span>
          </div>
        </div>
        <p style="color: #94a3b8; font-size: 11px; margin: 0;">
          GuardianPay Cybersecurity & ML Fraud Prevention System
        </p>
      </div>
    </body>
    </html>
    """
    return HTMLResponse(content=html_success, status_code=200)

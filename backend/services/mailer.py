import os
import smtplib
import hmac
import hashlib
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

# ==============================================================================
# CONFIGURACIÓN SMTP Y SEGURIDAD
# ==============================================================================
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
SMTP_EMAIL = os.getenv("SMTP_EMAIL", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SECRET_KEY = os.getenv("SECRET_KEY", "guardianpay_secret_super_key_2026")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://localhost:8000")


# ==============================================================================
# 1. TOKENS SEGUROS FIRMADOS (HMAC-SHA256) PARA EL MAGIC LINK
# ==============================================================================
def generate_freeze_token(phone: str, expires_minutes: int = 30) -> str:
    """Genera un token firmado con HMAC-SHA256 con expiración de 30 minutos."""
    expires_at = int(time.time()) + (expires_minutes * 60)
    data = f"{phone}:{expires_at}"
    signature = hmac.new(SECRET_KEY.encode(), data.encode(), hashlib.sha256).hexdigest()
    return f"{data}:{signature}"


def verify_freeze_token(token: str) -> dict:
    """
    Verifica la firma HMAC y la expiración.
    Retorna {'valid': True, 'phone': phone} o {'valid': False, 'reason': ...}
    """
    try:
        parts = token.split(":")
        if len(parts) != 3:
            return {"valid": False, "reason": "Formato de token inválido"}
        
        phone, expires_at_str, signature = parts
        expires_at = int(expires_at_str)

        # 1. Verificar si expiró
        if time.time() > expires_at:
            return {"valid": False, "reason": "El enlace de seguridad ha expirado (máximo 30 minutos)"}

        # 2. Verificar firma HMAC
        expected_data = f"{phone}:{expires_at_str}"
        expected_sig = hmac.new(SECRET_KEY.encode(), expected_data.encode(), hashlib.sha256).hexdigest()

        if not hmac.compare_digest(signature, expected_sig):
            return {"valid": False, "reason": "Firma criptográfica inválida o enlace manipulado"}

        return {"valid": True, "phone": phone}
    except Exception as e:
        return {"valid": False, "reason": f"Error validando token: {str(e)}"}


# ==============================================================================
# 2. ENVÍO DE CORREOS SMTP (GMAIL)
# ==============================================================================
def send_email(to_email: str, subject: str, html_content: str):
    """Envía un correo HTML por Gmail SMTP de forma segura."""
    if not to_email or "@" not in to_email:
        print(f"[MAILER] Destinatario inválido o ausente: {to_email}")
        return False

    if not SMTP_EMAIL or not SMTP_PASSWORD:
        print(f"[MAILER - SIMULACIÓN] (Configura SMTP_EMAIL y SMTP_PASSWORD en backend/.env)")
        print(f"         Destino: {to_email} | Asunto: {subject}")
        return True

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"GuardianPay Seguridad <{SMTP_EMAIL}>"
        msg["To"] = to_email

        part = MIMEText(html_content, "html")
        msg.attach(part)

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
            server.starttls()
            server.login(SMTP_EMAIL, SMTP_PASSWORD)
            server.sendmail(SMTP_EMAIL, to_email, msg.as_string())

        print(f"[MAILER - ÉXITO] Correo enviado a {to_email} | Asunto: {subject}")
        return True
    except Exception as e:
        print(f"[MAILER - ERROR] No se pudo enviar el correo a {to_email}: {e}")
        return False


# ==============================================================================
# 3. LAS 3 PLANTILLAS DE CORREOS DE GUARDIANPAY
# ==============================================================================

# CORREO 1: Comprobante digital de transferencia exitosa
def send_transfer_receipt(to_email: str, recipient_name: str, amount: float, op_code: str, hora: str):
    subject = f"Comprobante de Transferencia: S/ {amount:.2f} a {recipient_name} - GuardianPay"
    html = f"""
    <!DOCTYPE html>
    <html>
    <head><meta charset="utf-8"></head>
    <body style="font-family: Arial, sans-serif; background-color: #f8fafc; padding: 20px; margin: 0;">
      <div style="max-width: 500px; margin: 0 auto; background: #ffffff; border-radius: 16px; border: 1px solid #e2e8f0; overflow: hidden; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.05);">
        <div style="background: #6b21a8; padding: 24px; text-align: center; color: white;">
          <h1 style="margin: 0; font-size: 24px; font-weight: 800;">GuardianPay</h1>
          <p style="margin: 4px 0 0; font-size: 13px; opacity: 0.9;">Comprobante Digital de Transferencia</p>
        </div>
        <div style="padding: 24px;">
          <div style="text-align: center; padding: 16px 0;">
            <span style="font-size: 13px; color: #64748b; font-weight: bold;">MONTO TRANSFERIDO</span>
            <div style="font-size: 36px; font-weight: 900; color: #0f172a; margin-top: 4px;">S/ {amount:.2f}</div>
            <span style="display: inline-block; background: #ecfdf5; color: #047857; font-size: 11px; font-weight: bold; padding: 4px 10px; border-radius: 999px; margin-top: 8px;">
              ✓ Operación Exitosa
            </span>
          </div>
          <div style="border-top: 1px dashed #cbd5e1; border-bottom: 1px dashed #cbd5e1; padding: 16px 0; margin: 12px 0; font-size: 14px;">
            <div style="display: flex; justify-content: space-between; margin-bottom: 8px;">
              <span style="color: #64748b;">Destinatario:</span>
              <strong style="color: #0f172a;">{recipient_name}</strong>
            </div>
            <div style="display: flex; justify-content: space-between; margin-bottom: 8px;">
              <span style="color: #64748b;">Código de Operación:</span>
              <strong style="color: #0f172a; font-family: monospace;">{op_code}</strong>
            </div>
            <div style="display: flex; justify-content: space-between;">
              <span style="color: #64748b;">Fecha y Hora:</span>
              <span style="color: #0f172a;">Hoy, {hora}</span>
            </div>
          </div>
          <p style="font-size: 11px; color: #94a3b8; text-align: center; margin-top: 20px;">
            Transacción asegurada por GuardianShield AI Fraud Prevention.
          </p>
        </div>
      </div>
    </body>
    </html>
    """
    return send_email(to_email, subject, html)


# CORREO 2: Alerta urgente + Magic Link ("No fui yo - Congelar cuenta")
def send_fraud_alert_email(to_email: str, phone: str, amount: float, hora: str, location: str, reasons: list):
    token = generate_freeze_token(phone, expires_minutes=30)
    freeze_url = f"{PUBLIC_BASE_URL}/api/v1/auth/emergency-freeze?token={token}"

    reasons_html = "".join([f"<li style='margin-bottom: 4px;'>{r}</li>" for r in reasons]) if reasons else "<li>Parámetros transaccionales fuera de su comportamiento habitual</li>"

    subject = f"🚨 ALERTA DE SEGURIDAD: Operación sospechosa de S/ {amount:.2f} - GuardianPay"
    html = f"""
    <!DOCTYPE html>
    <html>
    <head><meta charset="utf-8"></head>
    <body style="font-family: Arial, sans-serif; background-color: #fef2f2; padding: 20px; margin: 0;">
      <div style="max-width: 500px; margin: 0 auto; background: #ffffff; border-radius: 16px; border: 2px solid #ef4444; overflow: hidden; box-shadow: 0 10px 15px -3px rgba(239,68,68,0.2);">
        <div style="background: #dc2626; padding: 20px; text-align: center; color: white;">
          <h1 style="margin: 0; font-size: 22px; font-weight: 900;">⚠️ ALERTA DE SEGURIDAD</h1>
          <p style="margin: 4px 0 0; font-size: 13px; font-weight: bold; opacity: 0.95;">Transacción Sospechosa Interceptada</p>
        </div>
        <div style="padding: 24px;">
          <p style="font-size: 14px; color: #334155; line-height: 1.5; margin-top: 0;">
            Nuestro motor de inteligencia artificial detectó un intento de transferencia con <strong>alto riesgo de fraude</strong> desde su cuenta:
          </p>
          <div style="background: #f8fafc; border-radius: 12px; padding: 14px; margin: 16px 0; font-size: 13px;">
            <p style="margin: 3px 0;"><strong>Monto:</strong> S/ {amount:.2f}</p>
            <p style="margin: 3px 0;"><strong>Hora detectada:</strong> {hora}</p>
            <p style="margin: 3px 0;"><strong>Ubicación detectada:</strong> {location}</p>
            <p style="margin: 8px 0 4px 0; font-weight: bold; color: #b91c1c;">Factores detonantes de la alerta:</p>
            <ul style="margin: 0; padding-left: 20px; color: #475569;">
              {reasons_html}
            </ul>
          </div>
          <p style="font-size: 13px; color: #64748b;">
            Si usted <strong>NO</strong> reconoció esta operación, use el botón de emergencia para congelar su cuenta de inmediato:
          </p>
          <div style="text-align: center; margin: 24px 0 16px;">
            <a href="{freeze_url}" target="_blank" style="display: inline-block; background-color: #dc2626; color: #ffffff; font-size: 14px; font-weight: 900; text-decoration: none; padding: 14px 24px; border-radius: 12px; box-shadow: 0 4px 6px -1px rgba(220,38,38,0.4);">
              🚨 NO FUI YO — CONGELAR MI CUENTA AHORA
            </a>
          </div>
          <p style="font-size: 11px; color: #94a3b8; text-align: center; margin: 0;">
            * Este enlace es válido por 30 minutos y está firmado criptográficamente.
          </p>
        </div>
      </div>
    </body>
    </html>
    """
    return send_email(to_email, subject, html)


# CORREO 3: Confirmación de cuenta congelada
def send_freeze_confirmation_email(to_email: str, phone: str):
    subject = "🔒 Tu cuenta GuardianPay ha sido congelada preventivamente"
    html = f"""
    <!DOCTYPE html>
    <html>
    <head><meta charset="utf-8"></head>
    <body style="font-family: Arial, sans-serif; background-color: #f8fafc; padding: 20px; margin: 0;">
      <div style="max-width: 500px; margin: 0 auto; background: #ffffff; border-radius: 16px; border: 1px solid #cbd5e1; overflow: hidden;">
        <div style="background: #0f172a; padding: 20px; text-align: center; color: white;">
          <h1 style="margin: 0; font-size: 22px; font-weight: 900;">GuardianPay SOC</h1>
          <p style="margin: 4px 0 0; font-size: 13px; color: #38bdf8;">Protocolo de Protección Activado</p>
        </div>
        <div style="padding: 24px;">
          <h2 style="font-size: 18px; color: #0f172a; margin-top: 0;">Tu cuenta fue congelada preventivamente</h2>
          <p style="font-size: 14px; color: #334155; line-height: 1.5;">
            En respuesta a tu solicitud de emergencia mediante el Magic Link, hemos bloqueado todas las transferencias e inicios de sesión asociados a tu línea <strong>{phone}</strong> durante las próximas <strong>24 horas</strong>.
          </p>
          <div style="background: #f1f5f9; border-left: 4px solid #0f172a; padding: 12px; margin: 16px 0; font-size: 13px; color: #334155;">
            ✓ Tus fondos están 100% a salvo y no podrán ser transferidos.<br>
            ✓ Se registró el evento en la auditoría de ciberseguridad.<br>
            ✓ El bloqueo se levantará automáticamente en 24 horas o contactando a soporte.
          </div>
          <p style="font-size: 12px; color: #64748b; text-align: center; margin-top: 20px;">
            Gracias por utilizar la seguridad proactiva de GuardianPay.
          </p>
        </div>
      </div>
    </body>
    </html>
    """
    return send_email(to_email, subject, html)

import React, { useState } from 'react';
import {
  X,
  User,
  Mail,
  Calendar,
  Phone,
  CreditCard,
  ShieldCheck,
  CheckCircle2,
  AlertCircle,
  Save
} from 'lucide-react';
import { actualizarPerfilAPI } from '../services/aiFraudEngine';

export default function ProfileModal({ user, onClose, onUpdated }) {
  const [name, setName] = useState(user?.name || '');
  const [email, setEmail] = useState(user?.email || '');
  const [birthDate, setBirthDate] = useState(user?.birth_date || '');
  const [isSaving, setIsSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErrorMsg('');
    setSuccessMsg('');

    if (!name.trim() || name.trim().length < 3) {
      setErrorMsg('El nombre completo debe tener al menos 3 caracteres.');
      return;
    }

    setIsSaving(true);
    const res = await actualizarPerfilAPI({
      phone: user?.phone,
      name: name.trim(),
      email: email.trim(),
      birthDate: birthDate.trim()
    });
    setIsSaving(false);

    if (res?.success && res.user) {
      setSuccessMsg('Perfil actualizado correctamente en MySQL.');
      if (onUpdated) onUpdated(res.user);
      setTimeout(() => {
        onClose();
      }, 900);
    } else {
      setErrorMsg(res?.error || 'No se pudo actualizar el perfil.');
    }
  };

  return (
    <div className="fixed inset-0 z-[9999] bg-slate-950/75 backdrop-blur-sm flex items-center justify-center p-4 animate-fade-in">
      <div className="w-full max-w-md bg-white rounded-3xl border border-slate-200 shadow-2xl overflow-hidden text-slate-800">
        {/* Header */}
        <div className="bg-yape-700 text-white px-6 py-5 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-12 h-12 rounded-full bg-mint text-slate-950 font-black text-base flex items-center justify-center border-2 border-white/30 shadow-sm">
              {user?.avatar || 'AL'}
            </div>
            <div>
              <h3 className="text-base font-extrabold tracking-tight">Mi Perfil GuardianPay</h3>
              <p className="text-[11px] text-yape-200">Actualiza tu nombre y correo Gmail para alertas</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="w-8 h-8 rounded-full bg-white/10 hover:bg-white/20 flex items-center justify-center transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Form */}
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {/* Info no editable */}
          <div className="grid grid-cols-2 gap-2.5 bg-slate-50 p-3 rounded-2xl border border-slate-200 text-xs">
            <div className="flex items-center gap-2 text-slate-600">
              <Phone className="w-3.5 h-3.5 text-yape-700" />
              <div>
                <div className="text-[10px] text-slate-400 font-semibold">Celular</div>
                <div className="font-bold text-slate-800">+51 {user?.phone}</div>
              </div>
            </div>
            <div className="flex items-center gap-2 text-slate-600">
              <CreditCard className="w-3.5 h-3.5 text-yape-700" />
              <div>
                <div className="text-[10px] text-slate-400 font-semibold">DNI / Cuenta</div>
                <div className="font-bold text-slate-800">{user?.dni || '---'}</div>
              </div>
            </div>
          </div>

          {/* Nombre */}
          <div>
            <label className="block text-xs font-bold text-slate-600 mb-1.5">Nombre completo</label>
            <div className="relative flex items-center">
              <User className="w-4 h-4 text-slate-400 absolute left-3.5" />
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Ej. Anthony Luque"
                className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:border-yape-700 focus:ring-2 focus:ring-yape-700/15 outline-none text-sm font-semibold text-slate-800"
              />
            </div>
          </div>

          {/* Correo Gmail */}
          <div>
            <label className="block text-xs font-bold text-slate-600 mb-1.5">
              Correo electrónico (Gmail de comprobantes y alertas)
            </label>
            <div className="relative flex items-center">
              <Mail className="w-4 h-4 text-slate-400 absolute left-3.5" />
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="tu_correo@gmail.com"
                className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:border-yape-700 focus:ring-2 focus:ring-yape-700/15 outline-none text-sm font-semibold text-slate-800"
              />
            </div>
          </div>

          {/* Fecha de nacimiento */}
          <div>
            <label className="block text-xs font-bold text-slate-600 mb-1.5">Fecha de nacimiento</label>
            <div className="relative flex items-center">
              <Calendar className="w-4 h-4 text-slate-400 absolute left-3.5" />
              <input
                type="date"
                value={birthDate}
                onChange={(e) => setBirthDate(e.target.value)}
                className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:border-yape-700 focus:ring-2 focus:ring-yape-700/15 outline-none text-sm font-semibold text-slate-800"
              />
            </div>
          </div>

          {/* Estado Biometría */}
          <div className="flex items-center justify-between px-3 py-2 rounded-xl bg-emerald-50 border border-emerald-200 text-xs">
            <span className="flex items-center gap-1.5 font-bold text-emerald-800">
              <ShieldCheck className="w-4 h-4 text-emerald-600" />
              Biometría Facial 3D:
            </span>
            <span className="font-extrabold text-emerald-700">
              {user?.hasBiometrics || user?.biometriaActiva ? 'Activa (128D)' : 'Sin enrolar'}
            </span>
          </div>

          {errorMsg && (
            <div className="p-2.5 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs font-bold flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{errorMsg}</span>
            </div>
          )}

          {successMsg && (
            <div className="p-2.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-bold flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              <span>{successMsg}</span>
            </div>
          )}

          <div className="flex items-center gap-2.5 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 py-2.5 px-4 rounded-xl border border-slate-200 text-slate-600 hover:bg-slate-50 text-xs font-bold cursor-pointer"
            >
              Cancelar
            </button>
            <button
              type="submit"
              disabled={isSaving}
              className="flex-1 py-2.5 px-4 rounded-xl bg-yape-700 hover:bg-yape-800 text-white text-xs font-bold flex items-center justify-center gap-1.5 shadow-sm cursor-pointer disabled:opacity-60"
            >
              <Save className="w-3.5 h-3.5 text-mint" />
              <span>{isSaving ? 'Guardando...' : 'Guardar Cambios'}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

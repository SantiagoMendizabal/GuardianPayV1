import React, { useState } from 'react';
import { 
  Eye, 
  EyeOff, 
  Send, 
  QrCode, 
  Receipt, 
  Smartphone, 
  Bell, 
  ShieldCheck, 
  ChevronRight, 
  Cpu, 
  LogOut,
  Sparkles,
  ScanFace,
  BarChart3,
  LockOpen,
  AlertTriangle,
  Pencil
} from 'lucide-react';

export default function DashboardScreen({
  user,
  transactions,
  onNavigateTransfer,
  onNavigateAuditoria,
  onLogout,
  isInspectorOpen,
  onToggleInspector,
  onOpenBiometricEnroll,
  onUnblockAccount,
  onOpenProfile
}) {
  // En Yape el saldo inicia oculto por defecto para mayor privacidad
  const [showBalance, setShowBalance] = useState(false);

  return (
    <div className="flex-1 flex flex-col justify-between bg-slate-50 text-slate-800 animate-fade-in overflow-y-auto">
      
      {/* Top App Bar - Solid Yape Purple */}
      <div className="bg-yape-700 text-white px-5 pt-5 sm:pt-3 pb-6 rounded-b-[32px] shadow-sm">
        
        {/* User Info Bar */}
        <div className="flex items-center justify-between mb-4">
          <button
            type="button"
            onClick={onOpenProfile}
            title="Editar perfil y correo Gmail"
            className="flex items-center gap-3 text-left group cursor-pointer rounded-2xl pr-2 py-0.5 hover:bg-white/10 transition-colors"
          >
            <div className="relative w-10 h-10 rounded-full bg-mint text-slate-950 font-black text-sm flex items-center justify-center border-2 border-white/20 group-hover:ring-2 group-hover:ring-white/50 transition-all">
              {user.avatar || "AL"}
              <span className="absolute -bottom-0.5 -right-0.5 w-4 h-4 rounded-full bg-white text-yape-700 flex items-center justify-center shadow-xs">
                <Pencil className="w-2.5 h-2.5" />
              </span>
            </div>
            <div>
              <div className="text-[11px] text-yape-200 font-medium">
                Hola, bienvenido · Editar perfil
              </div>
              <h2 className="text-base font-bold tracking-tight text-white">{user.name}</h2>
            </div>
          </button>

          <div className="flex items-center gap-2">
            <button
              onClick={onLogout}
              title="Cerrar sesión"
              className="w-8 h-8 rounded-full bg-white/10 hover:bg-white/20 text-white flex items-center justify-center transition-all cursor-pointer"
            >
              <LogOut className="w-4 h-4" />
            </button>
            <div className="w-8 h-8 rounded-full bg-white/10 flex items-center justify-center text-white relative">
              <Bell className="w-4 h-4" />
              <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-mint" />
            </div>
          </div>
        </div>

        {/* Balance Card - Estilo Yape con saldo oculto por defecto */}
        <div className="bg-white/10 rounded-2xl p-4 border border-white/10">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-yape-100 tracking-wide uppercase">Saldo Disponible</span>
            <button
              type="button"
              onClick={() => setShowBalance(!showBalance)}
              className="flex items-center gap-1.5 text-xs text-mint font-bold hover:text-white transition-colors cursor-pointer bg-black/20 px-2.5 py-1 rounded-full border border-white/10"
            >
              {showBalance ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
              <span>{showBalance ? "Ocultar" : "Mostrar saldo"}</span>
            </button>
          </div>

          <div className="flex items-baseline gap-2 py-1">
            <span className="text-sm font-extrabold text-mint">S/</span>
            <span className="text-2xl sm:text-3xl font-black tracking-tight text-white font-sans">
              {showBalance 
                ? Number(user.balance).toLocaleString('es-PE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
                : "••••••"
              }
            </span>
          </div>

          {/* AI Security Shield Badge */}
          <div className="mt-3 pt-2.5 border-t border-white/10 flex items-center justify-between text-[11px]">
            <div className="flex items-center gap-1.5 text-mint">
              <ShieldCheck className="w-3.5 h-3.5 text-mint" />
              <span className="font-semibold">Protección Antifraude Activa</span>
            </div>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={onOpenBiometricEnroll}
                className="text-[10px] text-mint font-semibold bg-mint/15 hover:bg-mint/25 border border-mint/30 px-2 py-0.5 rounded-full flex items-center gap-1 transition-all cursor-pointer"
                title="Registrar o actualizar biometría facial 3D"
              >
                <ScanFace className="w-3 h-3 text-mint" />
                <span>{user?.hasBiometrics || user?.biometriaActiva ? "Actualizar" : "Enrolar"}</span>
              </button>

              {onUnblockAccount && (
                <button
                  type="button"
                  onClick={onUnblockAccount}
                  className={`text-[10px] font-bold px-2 py-0.5 rounded-full flex items-center gap-1 transition-all cursor-pointer border ${
                    user?.cuentaBloqueada
                      ? 'bg-red-500 text-white border-red-600 animate-pulse'
                      : (user?.bloqueosConsecutivos > 0 || user?.intentosFallidosBiometria > 0)
                        ? 'bg-amber-400 text-slate-950 border-amber-300'
                        : 'bg-white/10 text-white/90 border-white/20 hover:bg-white/20'
                  }`}
                  title="Desbloquear cuenta para pruebas académicas"
                >
                  <LockOpen className="w-3 h-3" />
                  <span>{user?.cuentaBloqueada ? "Desbloquear (24h)" : "Desbloquear"}</span>
                </button>
              )}
            </div>
          </div>
        </div>

      </div>

      {/* BANNER DE CUENTA CONGELADA POR 24 HORAS */}
      {user?.cuentaBloqueada && (
        <div className="mx-5 my-2 p-3 bg-red-500/15 border-2 border-red-500 rounded-2xl flex items-start gap-2.5 animate-pulse shadow-sm">
          <AlertTriangle className="w-5 h-5 text-red-600 shrink-0 mt-0.5" />
          <div className="flex-1">
            <div className="text-xs font-black text-red-700 uppercase tracking-wide">
              🚨 Cuenta Congelada por 24 Horas
            </div>
            <div className="text-[11px] text-red-600 mt-0.5 leading-snug">
              Se bloquearon 3 transacciones por fallos consecutivos en reconocimiento facial. Las operaciones han sido restringidas por seguridad de tus fondos.
            </div>
            {onUnblockAccount && (
              <button
                type="button"
                onClick={onUnblockAccount}
                className="mt-2 px-3 py-1 bg-red-600 hover:bg-red-500 text-white text-[11px] font-bold rounded-xl flex items-center gap-1.5 transition-all shadow-sm cursor-pointer"
              >
                <LockOpen className="w-3.5 h-3.5" />
                <span>Desbloquear Cuenta Ahora (Modo Pruebas)</span>
              </button>
            )}
          </div>
        </div>
      )}

      {/* Main Content Area */}
      <div className="px-5 py-4 space-y-4 flex-1">
        
        {/* Main CTA: Transferir Dinero - Solid Yape Brand Button */}
        <button
          onClick={() => {
            if (user?.cuentaBloqueada) {
              alert("🚨 Tu cuenta se encuentra temporalmente congelada por 24 horas debido a 3 transacciones con fallos biométricos.\n\nUsa el botón 'Desbloquear Cuenta' para restablecerla para tus pruebas.");
              return;
            }
            onNavigateTransfer();
          }}
          className="w-full py-4 px-5 rounded-2xl bg-yape-700 hover:bg-yape-800 active:scale-[0.99] text-white font-bold shadow-md flex items-center justify-between group transition-all cursor-pointer border border-yape-600"
        >
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-xl bg-mint text-slate-950 flex items-center justify-center">
              <Send className="w-5 h-5 text-slate-950" />
            </div>
            <div className="text-left">
              <div className="text-base font-extrabold tracking-tight">Transferir Dinero</div>
              <div className="text-xs text-yape-200 font-normal">Envío inmediato con análisis de riesgo</div>
            </div>
          </div>
          <div className="w-8 h-8 rounded-full bg-white/10 flex items-center justify-center text-mint">
            <ChevronRight className="w-5 h-5" />
          </div>
        </button>

        {/* Quick Secondary Actions */}
        <div className="grid grid-cols-3 gap-2.5">
          <div className="bg-white p-2.5 rounded-2xl border border-slate-100 shadow-sm flex flex-col items-center text-center hover:shadow transition-all cursor-pointer">
            <div className="w-9 h-9 rounded-xl bg-yape-50 text-yape-700 flex items-center justify-center mb-1">
              <QrCode className="w-4 h-4" />
            </div>
            <span className="text-[11px] font-bold text-slate-700">Cobrar QR</span>
          </div>

          <div className="bg-white p-2.5 rounded-2xl border border-slate-100 shadow-sm flex flex-col items-center text-center hover:shadow transition-all cursor-pointer">
            <div className="w-9 h-9 rounded-xl bg-emerald-50 text-emerald-600 flex items-center justify-center mb-1">
              <Receipt className="w-4 h-4" />
            </div>
            <span className="text-[11px] font-bold text-slate-700">Servicios</span>
          </div>

          <div className="bg-white p-2.5 rounded-2xl border border-slate-100 shadow-sm flex flex-col items-center text-center hover:shadow transition-all cursor-pointer">
            <div className="w-9 h-9 rounded-xl bg-cyan-50 text-cyan-600 flex items-center justify-center mb-1">
              <Smartphone className="w-4 h-4" />
            </div>
            <span className="text-[11px] font-bold text-slate-700">Recargas</span>
          </div>
        </div>

        {/* Recent Transactions List (Last 3) */}
        <div className="bg-white rounded-2xl p-4 border border-slate-100 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">Últimos Movimientos</h3>
            <span className="text-[11px] font-semibold text-yape-700 cursor-pointer hover:underline">Ver todos</span>
          </div>

          <div className="space-y-3">
            {transactions.slice(0, 3).map((tx) => {
              const isIncome = tx.amount > 0 || tx.type === "ingreso";
              return (
                <div key={tx.id} className="flex items-center justify-between py-2 border-b border-slate-100 last:border-0">
                  {/* Left: Contact / Commerce and Date (No symbols) */}
                  <div className="text-left">
                    <div className="text-xs font-bold text-slate-800 line-clamp-1">{tx.title}</div>
                    <div className="text-[11px] text-slate-400 font-normal">{tx.date}</div>
                  </div>

                  {/* Right: Amount with + (green) or - (red) */}
                  <div className="text-right">
                    <div className={`text-xs font-black font-sans tracking-tight ${
                      isIncome ? 'text-emerald-600' : 'text-red-500'
                    }`}>
                      {isIncome ? "+ " : "- "}S/ {Math.abs(tx.amount).toFixed(2)}
                    </div>
                    <div className="text-[9px] text-slate-400 font-medium">
                      Riesgo {tx.riskScore}%
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

      </div>

      {/* Botón hacia Dashboard de Auditoría IA (SOC / XAI) */}
      <div className="px-5 pt-1 pb-1">
        <button
          type="button"
          onClick={onNavigateAuditoria}
          className="w-full bg-yape-50 hover:bg-yape-100 border border-yape-200 text-yape-800 p-3 rounded-2xl flex items-center justify-between transition-all cursor-pointer shadow-xs"
        >
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-yape-700 text-mint flex items-center justify-center">
              <BarChart3 className="w-4 h-4 text-mint" />
            </div>
            <div className="text-left">
              <div className="text-xs font-black text-slate-900">Dashboard de Auditoría IA</div>
              <div className="text-[10px] text-yape-700 font-semibold">Tasa de fraude & ranking de variables (XAI)</div>
            </div>
          </div>
          <div className="text-xs font-black text-yape-700 flex items-center gap-0.5">
            <span>Ver SOC</span>
            <ChevronRight className="w-4 h-4" />
          </div>
        </button>
      </div>

      {/* AI Inspector Switch Bar - Static Solid Styling */}
      <div className="px-5 pb-4 pt-1">
        <div className="bg-slate-900 text-white rounded-2xl p-3.5 border border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-slate-800 text-mint border border-slate-700 flex items-center justify-center">
              <Cpu className="w-4 h-4 text-mint" />
            </div>
            <div>
              <div className="text-xs font-bold text-white flex items-center gap-1.5">
                <span>Modo Inspector IA</span>
                <span className="w-2 h-2 rounded-full bg-mint" />
              </div>
              <div className="text-[10px] text-slate-400">Auditar cálculos del modelo</div>
            </div>
          </div>

          <label className="relative inline-flex items-center cursor-pointer">
            <input
              type="checkbox"
              checked={isInspectorOpen}
              onChange={onToggleInspector}
              className="sr-only peer"
            />
            <div className="w-11 h-6 bg-slate-700 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-mint"></div>
          </label>
        </div>
      </div>

    </div>
  );
}

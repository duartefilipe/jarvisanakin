package net.anakin.jarvis

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/**
 * Reabre o painel quando o celular liga.
 *
 * Num aparelho de parede isso é o esperado: faltou luz, voltou, o painel volta
 * junto — sem alguém ter de desbloquear e tocar no ícone.
 *
 * Só funciona se o app já tiver sido aberto uma vez depois de instalado (o
 * Android ignora receivers de apps que nunca rodaram) e se o fabricante não
 * bloquear o início automático. Em Xiaomi, Oppo e afins é preciso permitir
 * "iniciar automaticamente" nas configurações do aparelho.
 */
class AoLigar : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        val acao = intent.action ?: return
        val conhecida = acao == Intent.ACTION_BOOT_COMPLETED ||
            acao == Intent.ACTION_LOCKED_BOOT_COMPLETED ||
            acao == "android.intent.action.QUICKBOOT_POWERON" ||
            acao == "com.htc.intent.action.QUICKBOOT_POWERON" ||
            acao == Intent.ACTION_MY_PACKAGE_REPLACED
        if (!conhecida) return

        // sem pareamento não há painel para mostrar; abrir só confundiria
        if (!Pareamento.pareado(ctx)) return

        try {
            ctx.startActivity(Intent(ctx, MainActivity::class.java).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            })
        } catch (ex: Exception) {
            // Android 10+ barra abrir tela de fundo em alguns casos; o usuário
            // abre pelo ícone e nada mais acontece
        }
    }
}

package net.anakin.jarvis

import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.core.content.FileProvider
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

/**
 * Atualização pela rede, sem cabo e sem GitHub.
 *
 * O app pergunta ao server qual é a versão publicada, compara com a sua, baixa
 * o APK do próprio server da casa e abre o instalador do sistema.
 *
 * O Android **sempre** exige o toque do usuário para instalar: um aplicativo
 * comum não pode se atualizar em silêncio. O que dá para eliminar é o resto —
 * o cabo, o navegador, procurar o arquivo. Fica um toque em "Atualizar" e um
 * em "Instalar".
 */
object Atualizacao {

    data class Disponivel(val versionCode: Int, val versionName: String,
                          val size: Long, val sha256: String)

    fun versaoAtual(ctx: Context): Int = try {
        val info = ctx.packageManager.getPackageInfo(ctx.packageName, 0)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) info.longVersionCode.toInt()
        else @Suppress("DEPRECATION") info.versionCode
    } catch (ex: Exception) { 0 }

    /** Consulta o server. Devolve null quando não há nada mais novo. */
    fun verificar(ctx: Context): Disponivel? {
        val base = Pareamento.baseUrl(ctx) ?: return null
        return try {
            val conn = (URL("$base/api/app/latest").openConnection() as HttpURLConnection)
            conn.connectTimeout = 6000
            conn.readTimeout = 6000
            val texto = conn.inputStream.bufferedReader().use { it.readText() }
            conn.disconnect()
            val j = JSONObject(texto)
            if (!j.optBoolean("available")) return null
            val code = j.optInt("versionCode", 0)
            if (code <= versaoAtual(ctx)) return null
            Disponivel(code, j.optString("versionName"), j.optLong("size"), j.optString("sha256"))
        } catch (ex: Exception) {
            null   // server fora do ar não é erro: o painel continua funcionando
        }
    }

    /**
     * Baixa e confere o hash. O arquivo vai para o cache privado do app, que é
     * limpo pelo sistema quando falta espaço.
     */
    fun baixar(ctx: Context, alvo: Disponivel, progresso: (Int) -> Unit): File? {
        val base = Pareamento.baseUrl(ctx) ?: return null
        val pasta = File(ctx.cacheDir, "updates").apply { mkdirs() }
        // uma versão por arquivo: downloads antigos não se acumulam
        pasta.listFiles()?.forEach { it.delete() }
        val destino = File(pasta, "jarvis-${alvo.versionCode}.apk")
        return try {
            val conn = (URL("$base/api/app/apk").openConnection() as HttpURLConnection)
            conn.connectTimeout = 10000
            conn.readTimeout = 30000
            val total = if (alvo.size > 0) alvo.size else conn.contentLength.toLong()
            val digest = MessageDigest.getInstance("SHA-256")
            var lidos = 0L
            conn.inputStream.use { entrada ->
                destino.outputStream().use { saida ->
                    val buf = ByteArray(64 * 1024)
                    while (true) {
                        val n = entrada.read(buf)
                        if (n <= 0) break
                        saida.write(buf, 0, n)
                        digest.update(buf, 0, n)
                        lidos += n
                        if (total > 0) progresso(((lidos * 100) / total).toInt())
                    }
                }
            }
            conn.disconnect()
            val hash = digest.digest().joinToString("") { "%02x".format(it) }
            // o hash protege contra download truncado ou arquivo trocado no meio
            if (alvo.sha256.isNotBlank() && !hash.equals(alvo.sha256, true)) {
                destino.delete()
                return null
            }
            destino
        } catch (ex: Exception) {
            destino.delete()
            null
        }
    }

    /** Abre o instalador do sistema. O usuário confirma; não há como evitar. */
    fun instalar(ctx: Context, apk: File): Boolean {
        return try {
            val uri = FileProvider.getUriForFile(ctx, "${ctx.packageName}.files", apk)
            val intent = Intent(Intent.ACTION_VIEW).apply {
                setDataAndType(uri, "application/vnd.android.package-archive")
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            ctx.startActivity(intent)
            true
        } catch (ex: Exception) {
            false
        }
    }

    /**
     * A partir do Android 8 o usuário precisa permitir "instalar de fontes
     * desconhecidas" para este app. Devolve o Intent da tela certa, ou null
     * quando a permissão já existe.
     */
    fun precisaPermissao(ctx: Context): Intent? {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return null
        if (ctx.packageManager.canRequestPackageInstalls()) return null
        return Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
            android.net.Uri.parse("package:${ctx.packageName}"))
    }
}

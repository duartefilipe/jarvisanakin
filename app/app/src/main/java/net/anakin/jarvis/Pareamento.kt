package net.anakin.jarvis

import android.content.Context
import android.net.Uri
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/**
 * Onde o celular guarda com qual server ele fala e qual é o seu token.
 *
 * O token nasce de um código de uso único lido do QR code do painel, e só o
 * server sabe criá-lo. O código morre no primeiro uso.
 */
object Pareamento {
    private const val PREFS = "pareamento"
    private const val K_HOST = "host"
    private const val K_TOKEN = "token"
    private const val K_NOME = "nome"

    fun host(ctx: Context): String? =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(K_HOST, null)

    fun token(ctx: Context): String? =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(K_TOKEN, null)

    fun pareado(ctx: Context): Boolean = !host(ctx).isNullOrBlank() && !token(ctx).isNullOrBlank()

    fun esquecer(ctx: Context) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().clear().apply()
    }

    fun salvar(ctx: Context, host: String, token: String, nome: String) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putString(K_HOST, host).putString(K_TOKEN, token).putString(K_NOME, nome).apply()
    }

    fun baseUrl(ctx: Context): String? = host(ctx)?.let { "http://$it" }

    /** Lê jarvis://pair?host=...&code=... do QR code. */
    fun lerLink(uri: Uri?): Pair<String, String>? {
        if (uri == null || uri.scheme != "jarvis" || uri.host != "pair") return null
        val host = uri.getQueryParameter("host")?.trim().orEmpty()
        val code = uri.getQueryParameter("code")?.trim().orEmpty()
        if (host.isEmpty() || code.isEmpty()) return null
        if (!enderecoLocal(host)) return null
        return host to code
    }

    /**
     * Só aceita endereço de rede doméstica. Sem isso, um QR code de terceiro
     * apontaria o painel para um servidor na internet.
     */
    fun enderecoLocal(host: String): Boolean {
        val ip = host.substringBefore(':')
        if (ip.equals("localhost", true)) return true
        val p = ip.split('.')
        if (p.size != 4) return false
        val n = p.map { it.toIntOrNull() ?: return false }
        if (n.any { it !in 0..255 }) return false
        return when {
            n[0] == 10 -> true
            n[0] == 127 -> true
            n[0] == 192 && n[1] == 168 -> true
            n[0] == 172 && n[1] in 16..31 -> true
            n[0] == 100 && n[1] in 64..127 -> true   // Tailscale
            else -> false
        }
    }

    /** Troca o código pelo token. Devolve null com a razão da falha em [erro]. */
    fun trocar(ctx: Context, host: String, code: String, nome: String, erro: StringBuilder): Boolean {
        return try {
            val conn = (URL("http://$host/api/phone/claim").openConnection() as HttpURLConnection)
            conn.requestMethod = "POST"
            conn.connectTimeout = 8000
            conn.readTimeout = 8000
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json")
            val corpo = JSONObject().put("code", code).put("name", nome).toString()
            conn.outputStream.use { it.write(corpo.toByteArray()) }
            val codigo = conn.responseCode
            val texto = (if (codigo in 200..299) conn.inputStream else conn.errorStream)
                ?.bufferedReader()?.use { it.readText() }.orEmpty()
            conn.disconnect()
            if (codigo !in 200..299) {
                erro.append(
                    runCatching { JSONObject(texto).optString("error") }.getOrNull()
                        ?: "o server respondeu $codigo"
                )
                return false
            }
            val token = JSONObject(texto).optString("token")
            if (token.isBlank()) {
                erro.append("o server não devolveu um token")
                return false
            }
            salvar(ctx, host, token, nome)
            true
        } catch (ex: Exception) {
            erro.append("não alcancei o server: ${ex.message}")
            false
        }
    }
}

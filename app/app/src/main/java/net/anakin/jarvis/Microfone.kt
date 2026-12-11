package net.anakin.jarvis

import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.util.Base64
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.concurrent.thread
import kotlin.math.sqrt

/**
 * Grava uma pergunta: começa a ouvir, espera a pessoa falar e para sozinho
 * quando ela termina (um silêncio depois da fala). Devolve um WAV de 16 kHz,
 * mono, 16 bits — o formato que o reconhecimento de voz do Home Assistant lê.
 *
 * O celular não tem reconhecedor de voz próprio (o LineageOS vem sem os apps
 * do Google), então quem entende a fala é o Home Assistant; aqui só gravamos.
 */
class Microfone(private val aoTerminar: (wavBase64: String?, erro: String?) -> Unit,
                private val aoNivel: (Int) -> Unit) {

    @Volatile private var parar = false
    @Volatile var gravando = false
        private set

    fun comecar() {
        if (gravando) return
        parar = false
        gravando = true
        thread(name = "microfone") { gravar() }
    }

    fun encerrar() { parar = true }

    private fun gravar() {
        val taxa = Captura.TAXA
        val rec = try {
            Captura.abrir(taxa)  // meio segundo de folga
        } catch (e: SecurityException) {
            gravando = false
            aoTerminar(null, "sem permissão para o microfone")
            return
        }
        if (rec == null) {
            gravando = false
            aoTerminar(null, "o microfone está ocupado")
            return
        }
        val pcm = ByteArrayOutputStream()
        val bloco = ShortArray(taxa / 20)   // 50 ms
        val bytes = ByteBuffer.allocate(bloco.size * 2).order(ByteOrder.LITTLE_ENDIAN)
        // o ruído do ambiente é medido no começo; fala é o que passa bem dele
        var ruido = 0.0
        var amostrasRuido = 0
        var falou = false
        var silencio = 0
        var total = 0
        rec.startRecording()
        try {
            while (!parar) {
                val n = rec.read(bloco, 0, bloco.size)
                if (n <= 0) continue
                bytes.clear()
                var soma = 0.0
                for (i in 0 until n) {
                    bytes.putShort(bloco[i])
                    soma += bloco[i].toDouble() * bloco[i]
                }
                pcm.write(bytes.array(), 0, n * 2)
                val nivel = sqrt(soma / n)
                total += 50
                aoNivel(minOf(100, (nivel / 40).toInt()))
                if (amostrasRuido < 6) {          // os primeiros 300 ms
                    ruido += nivel; amostrasRuido++
                    continue
                }
                val limiar = maxOf(350.0, (ruido / amostrasRuido) * 2.5)
                if (nivel > limiar) { falou = true; silencio = 0 } else silencio += 50
                // terminou de falar: 1,2 s de silêncio depois da fala
                if (falou && silencio >= 1200) break
                // ninguém falou em 6 s, ou a pergunta passou de 15 s
                if (!falou && total >= 6000) break
                if (total >= 15000) break
            }
        } finally {
            rec.stop()
            rec.release()
            gravando = false
        }
        if (!falou) { aoTerminar(null, "não ouvi nada"); return }
        aoTerminar(Base64.encodeToString(wav(pcm.toByteArray(), taxa), Base64.NO_WRAP), null)
    }

    private fun wav(pcm: ByteArray, taxa: Int): ByteArray {
        val c = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN)
        c.put("RIFF".toByteArray()); c.putInt(36 + pcm.size); c.put("WAVE".toByteArray())
        c.put("fmt ".toByteArray()); c.putInt(16); c.putShort(1); c.putShort(1)
        c.putInt(taxa); c.putInt(taxa * 2); c.putShort(2); c.putShort(16)
        c.put("data".toByteArray()); c.putInt(pcm.size)
        return c.array() + pcm
    }
}

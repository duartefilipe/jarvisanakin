package net.anakin.jarvis

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.util.Log
import java.nio.FloatBuffer
import java.util.Random
import kotlin.concurrent.thread

/**
 * Fica ouvindo "Jarvis", como a Alexa ouve o nome dela.
 *
 * Usa os modelos do openWakeWord (melspectrograma -> embedding -> detector),
 * rodando no próprio celular: o som só sai daqui depois que a palavra é
 * ouvida, e aí quem grava a pergunta é o [Microfone]. O passo a passo é o
 * mesmo do openWakeWord em Python, que serviu de referência nos testes:
 * blocos de 80 ms, 76 quadros de espectro por embedding, 16 embeddings por
 * decisão.
 */
class PalavraDeAtivacao(context: Context, private val aoOuvir: (Float) -> Unit) {

    private val env = OrtEnvironment.getEnvironment()
    private val mel: OrtSession
    private val emb: OrtSession
    private val chave: OrtSession

    @Volatile private var ligado = false
    @Volatile var limiar = 0.5f
    private var linha: Thread? = null

    private val bloco = 1280            // 80 ms a 16 kHz
    private val bruto = FloatArray(bloco + 480)
    private val mels = ArrayDeque<FloatArray>()   // quadros de 32 bandas
    private val embs = ArrayDeque<FloatArray>()   // vetores de 96

    init {
        fun abrir(nome: String) = env.createSession(
            context.assets.open("oww/$nome").use { it.readBytes() }, OrtSession.SessionOptions())
        mel = abrir("melspectrogram.onnx")
        emb = abrir("embedding_model.onnx")
        chave = abrir("jarvis_v1.onnx")   // "Jarvis" sozinho ou "hey Jarvis"
        zerar()
    }

    /** Estado inicial igual ao do openWakeWord: espectro "1" e embeddings de ruído. */
    private fun zerar() {
        mels.clear(); embs.clear()
        repeat(76) { mels.addLast(FloatArray(32) { 1f }) }
        bruto.fill(0f)
        val r = Random(0)
        val ruido = FloatArray(bloco)
        repeat(50) {
            for (i in ruido.indices) ruido[i] = (r.nextInt(2000) - 1000).toFloat()
            passo(ruido, decidir = false)
        }
    }

    /** Um bloco de 80 ms; devolve a nota do detector (0 a 1). */
    private fun passo(amostras: FloatArray, decidir: Boolean = true): Float {
        // os últimos 1280+480 pontos: os 480 a mais completam a janela do espectro
        System.arraycopy(bruto, bloco, bruto, 0, 480)
        System.arraycopy(amostras, 0, bruto, 480, bloco)

        OnnxTensor.createTensor(env, FloatBuffer.wrap(bruto), longArrayOf(1, bruto.size.toLong())).use { t ->
            mel.run(mapOf("input" to t)).use { r ->
                val f = (r[0] as OnnxTensor).floatBuffer
                val quadros = f.remaining() / 32
                repeat(quadros) {
                    val q = FloatArray(32)
                    f.get(q)
                    for (i in q.indices) q[i] = q[i] / 10f + 2f
                    mels.addLast(q)
                }
            }
        }
        while (mels.size > 120) mels.removeFirst()

        val janela = FloatArray(76 * 32)
        val ultimos = mels.toList().takeLast(76)
        ultimos.forEachIndexed { i, q -> System.arraycopy(q, 0, janela, i * 32, 32) }
        OnnxTensor.createTensor(env, FloatBuffer.wrap(janela), longArrayOf(1, 76, 32, 1)).use { t ->
            emb.run(mapOf("input_1" to t)).use { r ->
                val v = FloatArray(96)
                (r[0] as OnnxTensor).floatBuffer.get(v)
                embs.addLast(v)
            }
        }
        while (embs.size > 16) embs.removeFirst()
        if (!decidir || embs.size < 16) return 0f

        val entrada = FloatArray(16 * 96)
        embs.forEachIndexed { i, v -> System.arraycopy(v, 0, entrada, i * 96, 96) }
        OnnxTensor.createTensor(env, FloatBuffer.wrap(entrada), longArrayOf(1, 16, 96)).use { t ->
            chave.run(mapOf(chave.inputNames.first() to t)).use { r ->
                return (r[0] as OnnxTensor).floatBuffer.get(0)
            }
        }
    }

    fun ligar() {
        if (ligado) return
        ligado = true
        linha = thread(name = "hey-jarvis") { ouvir() }
    }

    fun desligar() {
        ligado = false
        linha?.join(500)
        linha = null
    }

    private fun ouvir() {
        val rec = try { Captura.abrir(bloco * 4) } catch (e: SecurityException) { null }
        if (rec == null) { ligado = false; return }
        val pcm = ShortArray(bloco)
        val f = FloatArray(bloco)
        var seguidos = 0
        var contados = 0
        var maiorNota = 0f
        var maiorVolume = 0.0
        rec.startRecording()
        try {
            while (ligado) {
                var lidos = 0
                while (lidos < bloco && ligado) {
                    val n = rec.read(pcm, lidos, bloco - lidos)
                    if (n <= 0) break
                    lidos += n
                }
                if (lidos < bloco) continue
                var energia = 0.0
                for (i in 0 until bloco) { f[i] = pcm[i].toFloat(); energia += f[i] * f[i] }
                val nota = passo(f)
                // diagnóstico: a cada ~2 s, o volume e a maior nota do período
                maiorNota = maxOf(maiorNota, nota)
                maiorVolume = maxOf(maiorVolume, kotlin.math.sqrt(energia / bloco))
                if (++contados >= 25) {
                    if (maiorNota > 0.2f) Log.d("jarvis", "ouvindo: volume %.0f, nota %.3f".format(maiorVolume, maiorNota))
                    contados = 0; maiorNota = 0f; maiorVolume = 0.0
                }
                // um bloco acima do limiar basta (é o padrão do openWakeWord)
                if (nota >= limiar) {
                    seguidos = 1
                    Log.i("jarvis", "hey jarvis: %.2f".format(nota))
                    ligado = false
                    break
                }
            }
        } catch (e: Exception) {
            Log.e("jarvis", "detector parou", e)
            ligado = false
        } finally {
            rec.stop()
            rec.release()
        }
        if (seguidos > 0) {
            zerar()   // a próxima escuta começa limpa, sem o "hey jarvis" de agora
            aoOuvir(limiar)
        }
    }
}

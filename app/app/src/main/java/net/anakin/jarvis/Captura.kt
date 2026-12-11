package net.anakin.jarvis

import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.util.Log

/**
 * Abre o microfone a 16 kHz, mono, 16 bits.
 *
 * Alguns celulares (o Mi 5X com LineageOS, por exemplo) entregam só zeros
 * em certas fontes de áudio: a gravação "funciona", mas é silêncio puro.
 * Por isso, na primeira vez, cada fonte é testada por um instante e fica
 * guardada a primeira que trouxer som de verdade.
 */
object Captura {
    const val TAXA = 16000

    private val fontes = listOf(
        MediaRecorder.AudioSource.VOICE_RECOGNITION to "VOICE_RECOGNITION",
        MediaRecorder.AudioSource.MIC to "MIC",
        MediaRecorder.AudioSource.CAMCORDER to "CAMCORDER",
        MediaRecorder.AudioSource.VOICE_COMMUNICATION to "VOICE_COMMUNICATION",
        MediaRecorder.AudioSource.UNPROCESSED to "UNPROCESSED",
        MediaRecorder.AudioSource.DEFAULT to "DEFAULT",
    )

    @Volatile private var escolhida: Int? = null

    /** Onde guardar a fonte que deu certo, para não testar tudo a cada abertura. */
    var prefs: android.content.SharedPreferences? = null

    private fun criar(fonte: Int, buffer: Int): AudioRecord? {
        val minimo = AudioRecord.getMinBufferSize(TAXA, AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT)
        val rec = try {
            AudioRecord(fonte, TAXA, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT, maxOf(minimo, buffer))
        } catch (e: SecurityException) { throw e } catch (e: Exception) { return null }
        if (rec.state != AudioRecord.STATE_INITIALIZED) { rec.release(); return null }
        return rec
    }

    /** Grava ~0,5 s e diz se veio algum som (qualquer amostra diferente de zero). */
    private fun temSom(rec: AudioRecord): Boolean {
        val pcm = ShortArray(TAXA / 10)
        var pico = 0
        rec.startRecording()
        try {
            repeat(5) { volta ->
                val n = rec.read(pcm, 0, pcm.size)
                if (volta == 0) return@repeat   // o começo costuma vir zerado em todo lugar
                for (i in 0 until maxOf(n, 0)) pico = maxOf(pico, kotlin.math.abs(pcm[i].toInt()))
            }
        } finally { rec.stop() }
        return pico > 0
    }

    /**
     * Um AudioRecord pronto (ainda parado), ou null se o microfone estiver
     * ocupado. Lança SecurityException sem a permissão.
     */
    @Synchronized
    fun abrir(buffer: Int): AudioRecord? {
        escolhida?.let { return criar(it, buffer) }
        // a que deu certo da última vez é testada primeiro
        val guardada = prefs?.getInt("fonteAudio", -1) ?: -1
        val ordem = fontes.sortedBy { if (it.first == guardada) 0 else 1 }
        for ((fonte, nome) in ordem) {
            val rec = criar(fonte, buffer) ?: continue
            val ok = temSom(rec)
            Log.i("jarvis", "microfone: fonte $nome ${if (ok) "tem som" else "só zeros"}")
            if (ok) {
                escolhida = fonte
                prefs?.edit()?.putInt("fonteAudio", fonte)?.apply()
                return rec
            }
            rec.release()
        }
        // nenhuma trouxe som: fica com a padrão, e o diagnóstico mostra volume 0
        return criar(MediaRecorder.AudioSource.MIC, buffer)
    }
}

package net.anakin.jarvis

import android.annotation.SuppressLint
import android.content.Intent
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import kotlin.concurrent.thread

/**
 * O aplicativo é uma casca: o painel inteiro vem do server, que descreve os
 * widgets e os desenha. Por isso um widget novo não exige aplicativo novo —
 * ao contrário do PhoneBox, onde cada widget é código dentro do APK.
 *
 * Duas telas: pareamento (uma vez) e painel (o resto do tempo).
 */
class MainActivity : android.app.Activity() {

    private var web: WebView? = null

    // a pergunta por voz: grava aqui, quem entende é o Home Assistant
    private val microfone = Microfone(
        aoTerminar = { wav, erro ->
            val arg = if (wav != null) "'fim','$wav'" else "'erro','${(erro ?: "").replace("'", " ")}'"
            runOnUiThread {
                web?.evaluateJavascript("window.jarvisVoz && window.jarvisVoz($arg)", null)
                // pergunta gravada: volta a esperar o "hey Jarvis"
                retomarPalavra()
            }
        },
        aoNivel = { n ->
            runOnUiThread { web?.evaluateJavascript("window.jarvisVoz && window.jarvisVoz('nivel',$n)", null) }
        })
    private var ouvirDepoisDaPermissao = false

    // "hey Jarvis": o painel liga ou desliga, o app ouve enquanto está à frente
    @Volatile private var palavra: PalavraDeAtivacao? = null
    private var palavraLigada = false
    private var palavraLimiar = 0.5f
    private var naFrente = false
    private var carregandoPalavra = false
    private var pediuPermissao = false

    private fun temPermissaoMic() = Build.VERSION.SDK_INT < Build.VERSION_CODES.M ||
        checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) ==
        android.content.pm.PackageManager.PERMISSION_GRANTED

    private fun retomarPalavra() {
        val p = palavra
        if (!palavraLigada || !naFrente || microfone.gravando) { p?.desligar(); return }
        if (!temPermissaoMic()) {
            if (!pediuPermissao && Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                pediuPermissao = true
                requestPermissions(arrayOf(android.Manifest.permission.RECORD_AUDIO), 7)
            }
            return
        }
        if (p == null) {
            // os modelos levam um instante para carregar: fora da tela principal
            if (carregandoPalavra) return
            carregandoPalavra = true
            thread {
                val nova = runCatching {
                    PalavraDeAtivacao(this) { _ ->
                        runOnUiThread {
                            web?.evaluateJavascript("window.jarvisVoz && window.jarvisVoz('chamado')", null)
                            bipe()
                            comecarAOuvir()
                        }
                    }
                }.getOrNull()
                runOnUiThread {
                    carregandoPalavra = false
                    palavra = nova
                    nova?.limiar = palavraLimiar
                    if (nova != null) retomarPalavra()
                }
            }
            return
        }
        p.limiar = palavraLimiar
        p.ligar()
    }

    private fun bipe() {
        runCatching {
            android.media.ToneGenerator(android.media.AudioManager.STREAM_MUSIC, 70)
                .startTone(android.media.ToneGenerator.TONE_PROP_BEEP2, 180)
        }
    }

    override fun onResume() {
        super.onResume()
        naFrente = true
        retomarPalavra()
    }

    override fun onPause() {
        naFrente = false
        palavra?.desligar()
        microfone.encerrar()
        super.onPause()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Captura.prefs = getSharedPreferences("jarvis", MODE_PRIVATE)
        // o painel fica aceso enquanto está à frente: é um quadro na parede
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        // as barras são escondidas em onWindowFocusChanged, quando a janela já
        // existe; aqui só preparamos a janela para desenhar por baixo delas
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            window.setDecorFitsSystemWindows(false)
        }

        // QR code lido por fora abre o app já com os dados
        intent?.data?.let { uri ->
            Pareamento.lerLink(uri)?.let { (host, code) ->
                parear(host, code)
                return
            }
        }

        if (Pareamento.pareado(this)) mostrarPainel() else mostrarPareamento(null)
    }

    override fun onNewIntent(intent: Intent?) {
        super.onNewIntent(intent)
        intent?.data?.let { uri ->
            Pareamento.lerLink(uri)?.let { (host, code) -> parear(host, code) }
        }
    }

    /**
     * Esconde as barras do sistema. Num painel de parede elas só roubam espaço:
     * sem isso, a barra de status fica por cima da primeira linha de widgets.
     * Com "immersive sticky", deslizar do topo as mostra por alguns segundos.
     */
    private fun telaCheia() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            window.setDecorFitsSystemWindows(false)
            // insetsController só existe depois que a janela tem conteúdo; antes
            // disso ele é nulo e derruba o app. O try cobre as versões em que o
            // próprio getter lança NullPointerException.
            runCatching {
                window.decorView.windowInsetsController?.let { c ->
                    c.hide(android.view.WindowInsets.Type.systemBars())
                    c.systemBarsBehavior =
                        android.view.WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
                }
            }
        } else {
            @Suppress("DEPRECATION")
            window.decorView.systemUiVisibility =
                View.SYSTEM_UI_FLAG_LAYOUT_STABLE or
                View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION or
                View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN or
                View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or
                View.SYSTEM_UI_FLAG_FULLSCREEN or
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
        }
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        // o Android traz as barras de volta ao reganhar o foco; escondemos de novo
        if (hasFocus) telaCheia()
    }

    // ------------------------------------------------------------ pareamento
    private fun mostrarPareamento(avisoInicial: String?) {
        val raiz = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setBackgroundColor(Color.parseColor("#0F1115"))
            setPadding(60, 60, 60, 60)
        }
        raiz.addView(TextView(this).apply {
            text = "jarvisAnakin"
            textSize = 24f
            setTextColor(Color.parseColor("#E6E9EF"))
            gravity = Gravity.CENTER
        })
        raiz.addView(TextView(this).apply {
            text = "\nNo painel, abra Celulares e gere um código de pareamento.\n" +
                "Leia o QR code com a câmera, ou digite o endereço e o código abaixo.\n"
            textSize = 14f
            setTextColor(Color.parseColor("#8B93A7"))
            gravity = Gravity.CENTER
        })

        val campoHost = EditText(this).apply {
            hint = "192.168.31.229:8780"
            setTextColor(Color.parseColor("#E6E9EF"))
            setHintTextColor(Color.parseColor("#5A6274"))
        }
        val campoCodigo = EditText(this).apply {
            hint = "código do painel"
            setTextColor(Color.parseColor("#E6E9EF"))
            setHintTextColor(Color.parseColor("#5A6274"))
        }
        raiz.addView(campoHost)
        raiz.addView(campoCodigo)

        val aviso = TextView(this).apply {
            textSize = 13f
            setTextColor(Color.parseColor("#FF5C5C"))
            gravity = Gravity.CENTER
            text = avisoInicial.orEmpty()
        }

        raiz.addView(Button(this).apply {
            text = "Conectar"
            setOnClickListener {
                val host = campoHost.text.toString().trim()
                val code = campoCodigo.text.toString().trim()
                when {
                    host.isEmpty() || code.isEmpty() ->
                        aviso.text = "preencha o endereço e o código"
                    !Pareamento.enderecoLocal(host) ->
                        aviso.text = "só endereços da sua rede são aceitos"
                    else -> {
                        isEnabled = false
                        text = "conectando…"
                        parear(host, code) { erro ->
                            isEnabled = true
                            text = "Conectar"
                            aviso.text = erro
                        }
                    }
                }
            }
        })
        raiz.addView(aviso)
        setContentView(raiz)
    }

    private fun parear(host: String, code: String, aoFalhar: ((String) -> Unit)? = null) {
        thread {
            val erro = StringBuilder()
            val ok = Pareamento.trocar(this, host, code, Build.MODEL ?: "Celular", erro)
            runOnUiThread {
                if (ok) {
                    Toast.makeText(this, "conectado", Toast.LENGTH_SHORT).show()
                    mostrarPainel()
                } else if (aoFalhar != null) {
                    aoFalhar(erro.toString())
                } else {
                    mostrarPareamento(erro.toString())
                }
            }
        }
    }

    // ---------------------------------------------------------------- painel
    @SuppressLint("SetJavaScriptEnabled")
    private fun mostrarPainel() {
        val base = Pareamento.baseUrl(this)
        val token = Pareamento.token(this)
        if (base == null || token == null) { mostrarPareamento(null); return }

        val w = WebView(this)
        w.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            cacheMode = android.webkit.WebSettings.LOAD_DEFAULT
            // o painel reconhece esta marca e esconde o menu lateral, ficando
            // só com os widgets — é um quadro na parede, não uma tela de ajuste
            userAgentString = "$userAgentString JarvisApp/${Atualizacao.versaoAtual(this@MainActivity)}"
        }
        w.setBackgroundColor(Color.parseColor("#0F1115"))
        w.webViewClient = object : WebViewClient() {
            override fun onPageFinished(view: WebView?, url: String?) {
                // o painel passa a usar o token deste celular em toda chamada
                view?.evaluateJavascript(
                    """
                    (function () {
                      if (window.__jarvisToken) return;
                      window.__jarvisToken = '$token';
                      var f = window.fetch;
                      window.fetch = function (url, opts) {
                        opts = opts || {};
                        opts.headers = Object.assign({}, opts.headers,
                          { 'X-Phone-Token': window.__jarvisToken });
                        return f(url, opts);
                      };
                    })();
                    """.trimIndent(), null)
            }

            override fun onReceivedError(
                view: WebView?, req: android.webkit.WebResourceRequest?,
                err: android.webkit.WebResourceError?
            ) {
                // sem rede o painel mostra a própria mensagem; não troca de tela
            }
        }
        // a ponte é a marca mais confiável: o WebView de celular antigo às vezes
        // ignora o User-Agent personalizado, e aí o painel viria com menu
        w.addJavascriptInterface(object {
            @android.webkit.JavascriptInterface
            fun versao(): Int = Atualizacao.versaoAtual(this@MainActivity)

            /** O painel pergunta se pode oferecer o microfone. */
            @android.webkit.JavascriptInterface
            fun temMicrofone(): Boolean = true

            @android.webkit.JavascriptInterface
            fun ouvir() { runOnUiThread { comecarAOuvir() } }

            @android.webkit.JavascriptInterface
            fun pararDeOuvir() { microfone.encerrar() }

            /** O painel diz se o "hey Jarvis" fica ligado e com que sensibilidade. */
            @android.webkit.JavascriptInterface
            fun configurarPalavra(ligada: Boolean, limiar: Float) {
                runOnUiThread {
                    palavraLigada = ligada
                    palavraLimiar = limiar.coerceIn(0.1f, 0.95f)
                    retomarPalavra()
                }
            }
        }, "JarvisApp")

        // e a marca na URL cobre o caso de a ponte chegar tarde demais
        w.loadUrl(if (base.contains("?")) "$base&app=1" else "$base?app=1")
        web = w
        setContentView(w)

        verificarAtualizacao()
    }

    private fun comecarAOuvir() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M &&
            checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) !=
            android.content.pm.PackageManager.PERMISSION_GRANTED) {
            ouvirDepoisDaPermissao = true
            requestPermissions(arrayOf(android.Manifest.permission.RECORD_AUDIO), 7)
            return
        }
        web?.evaluateJavascript("window.jarvisVoz && window.jarvisVoz('ouvindo')", null)
        palavra?.desligar()
        microfone.comecar()
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>,
                                            grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode != 7) return
        val ok = grantResults.firstOrNull() == android.content.pm.PackageManager.PERMISSION_GRANTED
        if (ok) retomarPalavra()
        if (ok && ouvirDepoisDaPermissao) comecarAOuvir()
        else if (!ok) web?.evaluateJavascript(
            "window.jarvisVoz && window.jarvisVoz('erro','sem permissão para o microfone')", null)
        ouvirDepoisDaPermissao = false
    }

    override fun onBackPressed() {
        val w = web
        if (w != null && w.canGoBack()) w.goBack() else super.onBackPressed()
    }

    // ----------------------------------------------------------- atualização
    private fun verificarAtualizacao() {
        thread {
            val alvo = Atualizacao.verificar(this) ?: return@thread
            runOnUiThread { perguntarAtualizar(alvo) }
        }
    }

    private fun perguntarAtualizar(alvo: Atualizacao.Disponivel) {
        val mb = if (alvo.size > 0) " (%.1f MB)".format(alvo.size / 1048576.0) else ""
        android.app.AlertDialog.Builder(this)
            .setTitle("Atualização disponível")
            .setMessage("Versão ${alvo.versionName}$mb.\nBaixar do server e instalar?")
            .setPositiveButton("Atualizar") { _, _ -> baixarEInstalar(alvo) }
            .setNegativeButton("Agora não", null)
            .show()
    }

    private fun baixarEInstalar(alvo: Atualizacao.Disponivel) {
        // sem a permissão de fontes desconhecidas o instalador nem abre
        Atualizacao.precisaPermissao(this)?.let { intent ->
            Toast.makeText(this, "permita instalar apps deste aplicativo", Toast.LENGTH_LONG).show()
            startActivity(intent)
            return
        }
        val aviso = Toast.makeText(this, "baixando…", Toast.LENGTH_SHORT)
        aviso.show()
        thread {
            val apk = Atualizacao.baixar(this, alvo) { }
            runOnUiThread {
                if (apk == null) {
                    Toast.makeText(this, "o download falhou", Toast.LENGTH_LONG).show()
                } else if (!Atualizacao.instalar(this, apk)) {
                    Toast.makeText(this, "não consegui abrir o instalador", Toast.LENGTH_LONG).show()
                }
            }
        }
    }
}

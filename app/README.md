# jarvisAnakin — aplicativo Android

Uma casca de 1,5 MB. O painel inteiro vem do server, que descreve os widgets e
os desenha — por isso **widget novo não exige aplicativo novo**, ao contrário do
PhoneBox, onde cada widget é código dentro do APK.

| | |
|---|---|
| Tamanho | ~1,5 MB |
| Android mínimo | 7.0 (API 24) |
| Testado em | Mi 5X, Android 11 |
| Dependências | só `androidx.core` |

## Compilar

```powershell
# aponte o SDK
Copy-Item local.properties.exemplo local.properties   # e ajuste o caminho
.\gradlew.bat assembleRelease
```

O APK sai em `app/build/outputs/apk/release/app-release.apk`.

> **JDK:** o build usa o JDK do Android Studio, fixado em `gradle.properties`.
> Alguns JDKs (Microsoft 17.0.21.1, 21.0.13.1) relatam a versão com quatro
> partes, e o compilador Kotlin embutido no Gradle recusa esse formato com
> `IllegalArgumentException: 25.0.5.1`. Se o seu Android Studio estiver em outro
> caminho, ajuste `org.gradle.java.home`.

## Publicar uma versão

O nome do arquivo carrega a versão, e é assim que o server sabe o que oferecer:

```
jarvis-<versionCode>-<versionName>.apk
```

```powershell
# 1. suba o versionCode em app/build.gradle.kts
# 2. compile
.\gradlew.bat assembleRelease
# 3. copie para a pasta de APKs do server
Copy-Item app\build\outputs\apk\release\app-release.apk `
          ..\server\data\apk\jarvis-4-0.4.0.apk
```

Pronto. Os celulares percebem na próxima abertura.

## Assinatura

Sem keystore configurada, o build usa a chave de depuração — bom para testar.
Para distribuir, use **sempre a mesma chave**: o Android recusa atualizar um APK
assinado com chave diferente, e o usuário teria de desinstalar o aplicativo.

```powershell
$env:JARVIS_KEYSTORE = "C:\caminho\jarvis.jks"
$env:JARVIS_STORE_PASSWORD = "..."
$env:JARVIS_KEY_ALIAS = "jarvis"
$env:JARVIS_KEY_PASSWORD = "..."
.\gradlew.bat assembleRelease
```

## Como funciona

| Arquivo | Papel |
|---|---|
| [MainActivity.kt](app/src/main/java/net/anakin/jarvis/MainActivity.kt) | duas telas: pareamento e painel |
| [Pareamento.kt](app/src/main/java/net/anakin/jarvis/Pareamento.kt) | troca o código do QR por um token e o guarda |
| [Atualizacao.kt](app/src/main/java/net/anakin/jarvis/Atualizacao.kt) | consulta, baixa, confere o hash e abre o instalador |
| [AoLigar.kt](app/src/main/java/net/anakin/jarvis/AoLigar.kt) | reabre o painel quando o celular liga |

## Ao ligar o celular

O app volta sozinho — num painel de parede é o esperado: faltou luz, voltou,
o painel volta junto.

Duas condições: o app precisa ter sido aberto **uma vez** depois de instalado
(o Android ignora receivers de apps que nunca rodaram), e o fabricante não pode
estar bloqueando. Em **Xiaomi, Oppo e Vivo**, ative "Iniciar automaticamente"
nas configurações do aparelho e tire o app da otimização de bateria.

O painel recebe o token em cada chamada, injetado na WebView. O aplicativo se
identifica com `JarvisApp` no User-Agent, e o painel usa isso para esconder o
menu lateral — na parede é só o painel.

## O limite do Android

Um aplicativo comum **não pode se instalar em silêncio**. Sempre haverá a
confirmação do usuário. O que o OTA elimina é o resto: o cabo, o navegador,
procurar o arquivo no GitHub.

Fica assim: **um toque em "Atualizar", um em "Instalar"**.

Na primeira vez o Android pede a permissão "instalar apps desconhecidos" — o app
abre essa tela sozinho quando percebe que falta.

Instalação realmente silenciosa exigiria *device owner* (que obriga a resetar o
aparelho) ou ROM modificada. Não vale para o caso de uso.

## Segurança

- O QR code só é aceito se apontar para **endereço da rede local** (10/8,
  192.168/16, 172.16/12, 127/8, 100.64/10 do Tailscale). Um código de terceiro
  não consegue apontar o painel para um servidor na internet.
- O código de pareamento **vale uma vez** e vence em 5 minutos.
- O APK baixado é conferido por **SHA-256** antes de instalar.
- O download vai para o cache privado do aplicativo, não para a galeria.

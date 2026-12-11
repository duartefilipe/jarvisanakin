plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "net.anakin.jarvis"
    compileSdk = 35
    // o projeto não tem código nativo, mas o AGP procura um NDK mesmo assim;
    // apontar para o que está instalado evita o download de uma versão antiga
    ndkVersion = "27.1.12297006"

    defaultConfig {
        applicationId = "net.anakin.jarvis"
        // Android 7: cobre celular velho, que é justamente o caso de uso
        minSdk = 24
        targetSdk = 35
        // o versionCode é o que o OTA compara; suba a cada release
        versionCode = 17
        versionName = "0.17.0"
        // o detector da palavra "hey Jarvis" roda no ONNX Runtime, que é
        // nativo: só as arquiteturas de celular, para o APK não inchar
        ndk { abiFilters += listOf("arm64-v8a") }
    }

    signingConfigs {
        create("release") {
            // mesma chave sempre: o Android recusa atualizar um APK assinado
            // com chave diferente, e o usuário teria de desinstalar o app
            val store = System.getenv("JARVIS_KEYSTORE")
            if (store != null && file(store).exists()) {
                storeFile = file(store)
                storePassword = System.getenv("JARVIS_STORE_PASSWORD")
                keyAlias = System.getenv("JARVIS_KEY_ALIAS")
                keyPassword = System.getenv("JARVIS_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = if (System.getenv("JARVIS_KEYSTORE") != null) {
                signingConfigs.getByName("release")
            } else {
                // sem keystore o build usa a chave de depuração, para dar
                // para testar sem configurar nada
                signingConfigs.getByName("debug")
            }
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    // os modelos .onnx vão como estão, sem compressão
    androidResources { noCompress += "onnx" }
    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.20.0")
}

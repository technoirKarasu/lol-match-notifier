plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "io.github.technoirkarasu.lolnotifier"
    compileSdk = 34

    defaultConfig {
        applicationId = "io.github.technoirkarasu.lolnotifier"
        minSdk = 26
        targetSdk = 34
        versionCode = 7
        versionName = "0.6.0"
    }

    // 配るアプリは、公開していない鍵で署名する。鍵は GitHub の Secrets にだけ置き、
    // GitHub Actions がビルドのときに ANDROID_KEYSTORE_PATH などの環境変数で渡す。
    // 環境変数が無いとき（手元のビルド）は、Android 標準のデバッグ用の鍵で署名する。
    val keystorePath: String? = System.getenv("ANDROID_KEYSTORE_PATH")
    signingConfigs {
        if (keystorePath != null) {
            create("release") {
                storeFile = file(keystorePath)
                storePassword = System.getenv("ANDROID_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("ANDROID_KEY_ALIAS")
                keyPassword = System.getenv("ANDROID_KEY_PASSWORD")
            }
        }
    }
    buildTypes {
        getByName("debug") {
            if (keystorePath != null) {
                signingConfig = signingConfigs.getByName("release")
            }
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
}

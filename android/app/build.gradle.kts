plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.realitycheck.app"
    compileSdk = 35
    defaultConfig {
        applicationId = "com.realitycheck.app"
        minSdk = 30
        targetSdk = 35
        versionCode = 1
        versionName = "0.1"
        // For real phones, also old 32-bit ones: build-android.ps1 "-Pabis=arm64-v8a,armeabi-v7a". The emulator needs x86_64.
        ndk { abiFilters += (findProperty("abis") as String? ?: "arm64-v8a,x86_64").split(",") }
    }
    buildTypes { debug { isDebuggable = !project.hasProperty("abis") } }
    androidResources { noCompress += "onnx" }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }
}

dependencies {
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.32.0")
}

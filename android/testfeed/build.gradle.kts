// Only for testing on the fake phone: a feed that looks like TikTok to the radar, with our own test videos. Never install it on a real phone.
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.realitycheck.testfeed"
    compileSdk = 35
    defaultConfig {
        applicationId = "com.zhiliaoapp.musically"
        minSdk = 30
        targetSdk = 35
        versionCode = 1
        versionName = "test"
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }
}

dependencies {
    implementation("androidx.recyclerview:recyclerview:1.3.2")
}

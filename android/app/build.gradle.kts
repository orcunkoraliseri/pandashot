import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

val branding = Properties().apply {
    val file = rootProject.file("branding.properties")
    require(file.isFile) { "Missing branding.properties at ${file.absolutePath}" }
    file.inputStream().use { load(it) }
}
val brandAppName = branding.getProperty("appName")?.trim().orEmpty().ifEmpty { "PandaShot" }
val brandAppId = branding.getProperty("applicationId")?.trim().orEmpty().ifEmpty { "org.pandashot.android" }
val brandFolderName = branding.getProperty("folderName")?.trim().orEmpty().ifEmpty { "PandaShot" }

android {
    namespace = "org.pandashot.android"
    compileSdk = 35
    buildToolsVersion = "35.0.0"

    defaultConfig {
        applicationId = brandAppId
        minSdk = 29
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0"

        resValue("string", "app_name", brandAppName)
        buildConfigField("String", "APP_NAME", "\"$brandAppName\"")
        buildConfigField("String", "FOLDER_NAME", "\"$brandFolderName\"")

        ndk {
            abiFilters += listOf("arm64-v8a", "armeabi-v7a")
        }
    }

    signingConfigs {
        val ksPath = System.getenv("PANDASHOT_KEYSTORE")
        if (!ksPath.isNullOrBlank()) {
            create("release") {
                storeFile = file(ksPath)
                storePassword = System.getenv("PANDASHOT_KEYSTORE_PASS") ?: ""
                keyAlias = System.getenv("PANDASHOT_KEY_ALIAS") ?: "pandashot"
                keyPassword = System.getenv("PANDASHOT_KEY_PASS") ?: ""
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfigs.findByName("release")?.let { signingConfig = it }
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro",
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    packaging {
        jniLibs {
            useLegacyPackaging = false
        }
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
    }
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2024.12.01")
    implementation(composeBom)
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.exifinterface:exifinterface:1.3.7")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")

    testImplementation("junit:junit:4.13.2")
}

val syncLegalAssets by tasks.registering(Copy::class) {
    from(rootProject.file("../LICENSE"))
    from(rootProject.file("../THIRD_PARTY.md"))
    into(layout.projectDirectory.dir("src/main/assets"))
}

tasks.named("preBuild") {
    dependsOn(syncLegalAssets)
}

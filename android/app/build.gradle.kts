plugins {
  id("com.android.application")
  id("org.jetbrains.kotlin.plugin.compose")
}

android {
  namespace = "dev.backloginfinito.app"
  compileSdk { version = release(37) { minorApiLevel = 2 } }

  defaultConfig {
    applicationId = "dev.backloginfinito"
    minSdk = 26
    targetSdk = 36
    versionCode = (project.findProperty("VERSION_CODE") as String?)?.toInt() ?: 1
    versionName = (project.findProperty("VERSION_NAME") as String?) ?: "0.1.0"
  }

  signingConfigs {
    val keystore = System.getenv("BI_KEYSTORE_FILE")
    if (!keystore.isNullOrBlank()) {
      create("propia") {
        storeFile = file(keystore)
        storePassword = System.getenv("BI_KEYSTORE_PASSWORD")
        keyAlias = System.getenv("BI_KEY_ALIAS") ?: "bramante"
        keyPassword = System.getenv("BI_KEYSTORE_PASSWORD")
      }
    }
  }

  buildTypes {
    release {
      isMinifyEnabled = true
      isShrinkResources = true
      proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
      signingConfig = signingConfigs.findByName("propia") ?: signingConfigs.getByName("debug")
    }
  }

  compileOptions {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
  }

  buildFeatures { compose = true }

  packaging { resources { excludes += "/META-INF/{AL2.0,LGPL2.1,INDEX.LIST,io.netty.versions.properties}" } }
}

dependencies {
  implementation(project(":shared"))
  implementation("androidx.core:core-ktx:1.19.1")
  implementation("androidx.activity:activity-compose:1.13.0")
  implementation("androidx.compose.runtime:runtime:1.13.0")
  implementation("androidx.work:work-runtime-ktx:2.12.0")
  implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.11.0")
}

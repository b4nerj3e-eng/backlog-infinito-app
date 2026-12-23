import org.jetbrains.kotlin.gradle.ExperimentalWasmDsl

plugins {
  id("org.jetbrains.kotlin.multiplatform")
  id("com.android.kotlin.multiplatform.library")
  id("org.jetbrains.kotlin.plugin.compose")
  id("org.jetbrains.kotlin.plugin.serialization")
  id("org.jetbrains.compose")
}

val composeVersion = "1.13.0"
val ktorVersion = "3.6.2"
val coilVersion = "3.6.3"

compose.resources { packageOfResClass = "dev.backloginfinito.shared.resources" }

kotlin {
  android {
    namespace = "dev.backloginfinito.shared"
    compileSdk { version = release(37) { minorApiLevel = 2 } }
    minSdk = 26
    // Para la letra Outfit (composeResources/font)
    androidResources { enable = true }
  }

  @OptIn(ExperimentalWasmDsl::class)
  wasmJs {
    outputModuleName.set("backlog")
    browser { commonWebpackConfig { outputFileName = "backlog.js" } }
    binaries.executable()
  }

  sourceSets {
    commonMain.dependencies {
      implementation("org.jetbrains.compose.runtime:runtime:$composeVersion")
      implementation("org.jetbrains.compose.foundation:foundation:$composeVersion")
      implementation("org.jetbrains.compose.ui:ui:$composeVersion")
      implementation("org.jetbrains.compose.material3:material3:$composeVersion")
      implementation("org.jetbrains.compose.material:material-icons-extended:1.7.3")
      implementation("org.jetbrains.compose.components:components-resources:$composeVersion")
      implementation("org.jetbrains.kotlinx:kotlinx-coroutines-core:1.11.0")
      implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.13.0")
      implementation("io.ktor:ktor-client-core:$ktorVersion")
      implementation("io.ktor:ktor-client-content-negotiation:$ktorVersion")
      implementation("io.ktor:ktor-serialization-kotlinx-json:$ktorVersion")
      implementation("io.coil-kt.coil3:coil-compose:$coilVersion")
      implementation("io.coil-kt.coil3:coil-network-ktor3:$coilVersion")
    }
    androidMain.dependencies {
      implementation("androidx.activity:activity-compose:1.13.0")
      implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.11.0")
      implementation("io.ktor:ktor-client-okhttp:$ktorVersion")
    }
    wasmJsMain.dependencies {
      implementation("io.ktor:ktor-client-js:$ktorVersion")
    }
  }
}

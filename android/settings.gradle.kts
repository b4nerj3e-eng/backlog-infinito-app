pluginManagement {
  repositories {
    google()
    mavenCentral()
    gradlePluginPortal()
  }
}

// PREFER_PROJECT: el plugin de Kotlin/Wasm añade sus propios repositorios (Node.js, Yarn, Binaryen).
dependencyResolutionManagement {
  repositoriesMode.set(RepositoriesMode.PREFER_PROJECT)
  repositories {
    google()
    mavenCentral()
  }
}

rootProject.name = "backlog-infinito"
include(":shared", ":app")

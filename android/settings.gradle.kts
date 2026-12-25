pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }
dependencyResolutionManagement { repositories { google(); mavenCentral() } }
rootProject.name = "RealityCheck"
include(":app")
include(":testfeed") // a TikTok look-alike for the fake phone only

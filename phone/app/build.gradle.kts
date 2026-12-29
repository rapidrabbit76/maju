import java.util.Properties
import java.util.zip.ZipFile

plugins { id("com.android.application") }

abstract class CollectNotices : DefaultTask() {
    @get:InputFiles abstract val archives: ConfigurableFileCollection
    @get:InputFiles abstract val docs: ConfigurableFileCollection
    @get:OutputDirectory abstract val noticesDir: DirectoryProperty

    @TaskAction fun collect() {
        val output = noticesDir.get().asFile.resolve("licenses")
        output.deleteRecursively()
        output.mkdirs()
        docs.forEach { it.copyTo(output.resolve(it.name)) }
        val files = archives.files.sortedBy { it.name }
        output.resolve("dependencies.txt").writeText(files.joinToString("\n") { it.name } + "\n")
        for (file in files.filter { it.extension == "aar" || it.extension == "jar" }) {
            ZipFile(file).use { zip ->
                for (entry in zip.entries()) {
                    val name = entry.name.substringAfterLast('/')
                    if (!name.matches(Regex("(?i)(third_party_licenses|license|notice|copying)([.-][a-z0-9_.-]+)?"))) continue
                    val target = output.resolve(file.name).resolve(name)
                    target.parentFile.mkdirs()
                    zip.getInputStream(entry).use { input -> target.outputStream().use { input.copyTo(it) } }
                }
            }
        }
        check(output.walk().any { it.parentFile.name.startsWith("face-detection-") && it.name == "third_party_licenses.txt" && it.length() > 0 })
    }
}

androidComponents.onVariants { variant ->
    val notices = tasks.register<CollectNotices>("collect${variant.name.replaceFirstChar { it.uppercase() }}Notices") {
        archives.from(variant.runtimeConfiguration.incoming.artifacts.artifactFiles)
        docs.from(rootProject.file("../LICENSE"), rootProject.file("../THIRD_PARTY.md"),
            rootProject.file("../brain/maju/web/SO101-LICENSE.txt"))
    }
    variant.sources.assets?.addGeneratedSourceDirectory(notices, CollectNotices::noticesDir)
}

android {
    namespace = "dev.yslee.maju"
    compileSdk = 37
    defaultConfig {
        applicationId = "dev.yslee.dumdum"
        minSdk = 29
        targetSdk = 36
        versionCode = 22
        versionName = "0.0.4"
        ndk { abiFilters += "arm64-v8a" }
    }
    // 배포용 열쇠. 없으면 debug 빌드만 쓸 수 있다.
    val config = File(System.getProperty("user.home"), ".config")
    val signingDir = config.resolve("maju").takeIf { it.resolve("release.properties").exists() } ?: config.resolve("dumdum")
    val keys = Properties().apply { signingDir.resolve("release.properties").takeIf { it.exists() }?.inputStream()?.use(::load) }
    signingConfigs.create("release") {
        keys.getProperty("file")?.let { storeFile = File(it) }
        storePassword = keys.getProperty("password")
        keyAlias = keys.getProperty("alias", signingDir.name)
        keyPassword = keys.getProperty("password")
    }
    buildTypes.getByName("release") { if (keys.containsKey("file")) signingConfig = signingConfigs.getByName("release") }
    testOptions.unitTests.isIncludeAndroidResources = true
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    implementation("androidx.activity:activity:1.13.1")
    implementation("androidx.camera:camera-camera2:1.7.0")
    implementation("androidx.camera:camera-lifecycle:1.7.0")
    implementation("com.google.mlkit:face-detection:16.1.7")
    implementation("com.squareup.okhttp3:okhttp:5.5.1")
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.robolectric:robolectric:4.16")
}

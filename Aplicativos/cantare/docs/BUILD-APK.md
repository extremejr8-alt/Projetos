# Build do APK do Cantare

Este documento descreve como compilar o APK do Cantare.

## Pré-requisitos

- JDK 17+
- Android SDK (API 34)
- Android NDK r26c (opcional, para código nativo futuro)
- Gradle 8.3+

## Build Local

### 1. Configurar ambiente

```bash
cd /workspace/Projetos/Aplicativos/cantare/android

# Tornar gradlew executável
chmod +x gradlew
```

### 2. Build Debug

```bash
./gradlew assembleDebug
```

O APK será gerado em:
```
app/build/outputs/apk/debug/app-debug.apk
```

### 3. Build Release

```bash
./gradlew assembleRelease
```

O APK será gerado em:
```
app/build/outputs/apk/release/app-release-unsigned.apk
```

**Nota**: O APK de release não é assinado por padrão. Para distribuição na Play Store, é necessário configurar assinatura.

## Build via GitHub Actions

O build automático é configurado em `.github/workflows/android-build.yml`.

### Trigger automático
```bash
git tag v0.1.0-alpha
git push origin v0.1.0-alpha
```

Isso dispara o workflow que:
1. Faz build do APK debug e release
2. Faz upload dos artefatos
3. Cria uma Release no GitHub com o APK anexado

### Trigger manual
Acesse Actions > Android Build and Release > Run workflow
Informe a versão (ex: `v0.1.0-alpha`)

## Estrutura de Saída

```
android/app/build/outputs/apk/
├── debug/
│   └── app-debug.apk          # Para testes internos
└── release/
    └── app-release-unsigned.apk  # Para distribuição
```

## Assinatura do APK (Para Play Store)

Crie `android/keystore.properties`:
```properties
storeFile=../keystore.jks
storePassword=your_store_password
keyAlias=cantare
keyPassword=your_key_password
```

Adicione ao `app/build.gradle.kts`:
```kotlin
signingConfigs {
    create("release") {
        val props = Properties().apply { load(FileInputStream("keystore.properties")) }
        setStoreFile(file(props["storeFile"] as String))
        setStorePassword(props["storePassword"] as String)
        setKeyAlias(props["keyAlias"] as String)
        setKeyPassword(props["keyPassword"] as String)
    }
}

buildTypes {
    release {
        signingConfig = signingConfigs.getByName("release")
        // ...
    }
}
```

Gere o keystore:
```bash
keytool -genkeypair -v -keystore keystore.jks -keyalg RSA -keysize 2048 -validity 10000 -alias cantare
```

## Verificação do APK

```bash
# Verificar assinatura
apksigner verify --print-certs app/build/outputs/apk/release/app-release.apk

# Verificar conteúdo
aapt dump badging app/build/outputs/apk/release/app-release.apk

# Tamanho
ls -lh app/build/outputs/apk/release/app-release-unsigned.apk
```

## Troubleshooting

### Erro: "Could not find method kapt()"
Adicione plugin KSP no `build.gradle.kts` root:
```kotlin
id("com.google.devtools.ksp") version "1.9.20-1.0.13" apply false
```

### Erro: "NDK not configured"
Instale NDK:
```bash
sdkmanager "ndk;26.1.10909125"
```

### Erro: "Could not find method compose()"
Verifique `composeOptions` no `build.gradle.kts`:
```kotlin
composeOptions {
    kotlinCompilerExtensionVersion = "1.5.10"
}
```

### Build falha com "OutOfMemoryError"
Aumente heap do Gradle em `gradle.properties`:
```properties
org.gradle.jvmargs=-Xmx4096m -Dfile.encoding=UTF-8
```

## Variáveis de Ambiente Úteis

```bash
export ANDROID_HOME=$HOME/Android/Sdk
export PATH=$PATH:$ANDROID_HOME/platform-tools:$ANDROID_HOME/cmdline-tools/latest/bin
export JAVA_HOME=/usr/lib/jvm/java-17-openjdk
```

## Verificação Rápida

```bash
# Verificar Java
java -version
# Deve ser 17+

# Verificar Gradle
./gradlew --version

# Verificar Android SDK
sdkmanager --list | grep "build-tools\|platforms"
```
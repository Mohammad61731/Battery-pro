#!/usr/bin/env python3
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import os, re, sys

archive = Path(sys.argv[1])
tmp = archive.with_suffix(".sanitized.zip")
gradle_path = "app/build.gradle.kts"
manifest_path = "app/src/main/AndroidManifest.xml"
gradle = """plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
}

android {
    val releaseStorePath = System.getenv("BP_KEYSTORE_PATH")
    val releaseStorePassword = System.getenv("BP_STORE_PASSWORD")
    val releaseAlias = System.getenv("BP_KEY_ALIAS")
    val releaseKeyPassword = System.getenv("BP_KEY_PASSWORD")
    val hasReleaseSigning = listOf(
        releaseStorePath, releaseStorePassword, releaseAlias, releaseKeyPassword
    ).all { !it.isNullOrBlank() }

    namespace = "com.batterypro"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.batterypro"
        minSdk = 30
        targetSdk = 34
        versionCode = 17
        versionName = "5.2"
        ndk { abiFilters += listOf("arm64-v8a", "armeabi-v7a") }
    }

    signingConfigs {
        if (hasReleaseSigning) {
            create("bpRelease") {
                storeFile = file(releaseStorePath!!)
                storePassword = releaseStorePassword!!
                keyAlias = releaseAlias!!
                keyPassword = releaseKeyPassword!!
            }
        }
    }

    buildTypes {
        getByName("debug") {
            isDebuggable = true
            isMinifyEnabled = false
            isShrinkResources = false
        }
        getByName("release") {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
            if (hasReleaseSigning) {
                signingConfig = signingConfigs.getByName("bpRelease")
            }
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures { compose = true }
    packaging {
        resources {
            excludes += setOf(
                "META-INF/versions/9/OSGI-INF/MANIFEST.MF",
                "META-INF/{AL2.0,LGPL2.1}"
            )
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
    }
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.activity.compose)
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.foundation)
    implementation(libs.androidx.compose.material3)
    implementation(libs.kotlinx.coroutines.android)
    implementation(libs.libadb.android)
    implementation(libs.conscrypt.android)
    implementation(libs.bouncycastle.prov)
    implementation(libs.bouncycastle.pkix)
}
"""
with ZipFile(archive, "r") as src:
    items = [(i, src.read(i.filename)) for i in src.infolist()
             if Path(i.filename).name.lower() not in {"bp.keystore", "bp.jks"}]
names = {i.filename for i, _ in items}
if gradle_path not in names or manifest_path not in names:
    raise SystemExit("Required Android project files missing from source archive")
# The version comes from the uploaded archive; only plain numbers are accepted.
for info, data in items:
    if info.filename == gradle_path:
        original = data.decode("utf-8")
        code = re.search(r'^\s*versionCode\s*=\s*(\d+)\s*$', original, re.M)
        name = re.search(r'^\s*versionName\s*=\s*"(\d+(?:\.\d+)*)"\s*$', original, re.M)
        if not code or not name:
            raise SystemExit("versionCode/versionName not found in source archive")
        gradle = gradle.replace("versionCode = 17", "versionCode = " + code.group(1))
        gradle = gradle.replace('versionName = "5.2"', 'versionName = "' + name.group(1) + '"')
out = []
for info, data in items:
    if info.filename == gradle_path:
        data = gradle.encode("utf-8")
    elif info.filename == manifest_path:
        text = data.decode("utf-8").replace('android:allowBackup="true"', 'android:allowBackup="false"')
        if 'android:allowBackup="false"' not in text:
            text = text.replace("<application", '<application android:allowBackup="false"', 1)
        data = text.encode("utf-8")
    out.append((info, data))
with ZipFile(tmp, "w", ZIP_DEFLATED) as dst:
    for info, data in out:
        dst.writestr(info, data)
os.replace(tmp, archive)
with ZipFile(archive, "r") as check:
    if any(Path(n).name.lower() in {"bp.keystore", "bp.jks"} for n in check.namelist()):
        raise SystemExit("Embedded signing key remains in archive")
    if check.read(gradle_path).decode("utf-8") != gradle:
        raise SystemExit("Gradle build file verification failed")
print("Sanitized source archive and replaced Gradle build file.")

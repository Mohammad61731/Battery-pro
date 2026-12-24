#!/usr/bin/env python3
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import os, re, sys, tempfile

archive = Path(sys.argv[1])
tmp = archive.with_suffix(".sanitized.zip")
with ZipFile(archive) as src:
    files = [(i, src.read(i.filename)) for i in src.infolist()
             if Path(i.filename).name.lower() not in {"bp.keystore", "bp.jks"}]
seen = {i.filename for i, _ in files}
gradle_path = "app/build.gradle.kts"
manifest_path = "app/src/main/AndroidManifest.xml"
if gradle_path not in seen or manifest_path not in seen:
    raise SystemExit("Required Android project files were not found in BatteryPro.zip")

out = []
for info, data in files:
    name = info.filename
    if name == gradle_path:
        text = data.decode("utf-8")
        text = re.sub(
            r'    signingConfigs\s*\{.*?\n    \}\n    buildTypes\s*\{',
            '''    val releaseStorePath = System.getenv("BP_KEYSTORE_PATH")
    val releaseStorePassword = System.getenv("BP_STORE_PASSWORD")
    val releaseAlias = System.getenv("BP_KEY_ALIAS")
    val releaseKeyPassword = System.getenv("BP_KEY_PASSWORD")
    val hasReleaseSigning = listOf(
        releaseStorePath, releaseStorePassword, releaseAlias, releaseKeyPassword
    ).all { !it.isNullOrBlank() }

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
    buildTypes {''',
            text, count=1, flags=re.S
        )
        text = re.sub(
            r'        // The CI builds assembleDebug,.*?\n        \}\n    \}',
            '''        getByName("debug") {
            // Use the standard Android debug key; never ship this as an official release.
            isDebuggable = true
            isMinifyEnabled = false
            isShrinkResources = false
        }
        getByName("release") {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            if (hasReleaseSigning) {
                signingConfig = signingConfigs.getByName("bpRelease")
            }
        }
    }''',
            text, count=1, flags=re.S
        )

# Normalize signing environment declarations after reprocessing an already-patched archive.
decl = """    val releaseStorePath = System.getenv("BP_KEYSTORE_PATH")
    val releaseStorePassword = System.getenv("BP_STORE_PASSWORD")
    val releaseAlias = System.getenv("BP_KEY_ALIAS")
    val releaseKeyPassword = System.getenv("BP_KEY_PASSWORD")
    val hasReleaseSigning = listOf(
        releaseStorePath, releaseStorePassword, releaseAlias, releaseKeyPassword
    ).all { !it.isNullOrBlank() }
"""
decl_pattern = re.compile(
    r'(?ms)^\s*val releaseStorePath = System\.getenv\("BP_KEYSTORE_PATH"\)\n'
    r'\s*val releaseStorePassword = System\.getenv\("BP_STORE_PASSWORD"\)\n'
    r'\s*val releaseAlias = System\.getenv\("BP_KEY_ALIAS"\)\n'
    r'\s*val releaseKeyPassword = System\.getenv\("BP_KEY_PASSWORD"\)\n'
    r'\s*val hasReleaseSigning = listOf\(\n'
    r'\s*releaseStorePath, releaseStorePassword, releaseAlias, releaseKeyPassword\n'
    r'\s*\)\.all \{ !it\.isNullOrBlank\(\) \}\n?'
)
text = decl_pattern.sub("", text)
if "android {" not in text:
    raise SystemExit("Android block not found while normalizing signing declarations")
text = text.replace("android {", "android {\n" + decl, 1)
if text.count('val releaseStorePath = System.getenv("BP_KEYSTORE_PATH")') != 1:
    raise SystemExit("Signing environment declarations are not unique")
if text.count("val hasReleaseSigning = listOf(") != 1:
    raise SystemExit("Release signing condition is not unique")
data = text.encode("utf-8")

        if 'create("bp")' in text or 'storePassword = "batterypro"' in text or 'keyPassword = "batterypro"' in text:
            raise SystemExit("Could not remove hard-coded signing credentials")
        if 'getByName("release")' not in text or 'BP_KEYSTORE_PATH' not in text:
            raise SystemExit("Gradle signing configuration patch did not apply")
        data = text.encode("utf-8")
    elif name == manifest_path:
        text = data.decode("utf-8")
        text = re.sub(r'android:allowBackup="true"', 'android:allowBackup="false"', text)
        if 'android:allowBackup="false"' not in text:
            text = text.replace("<application", '<application android:allowBackup="false"', 1)
        data = text.encode("utf-8")
    out.append((info, data))

with ZipFile(tmp, "w", ZIP_DEFLATED) as dst:
    for info, data in out:
        dst.writestr(info, data)
os.replace(tmp, archive)
with ZipFile(archive) as check:
    names = check.namelist()
    assert not any(Path(n).name.lower() in {"bp.keystore", "bp.jks"} for n in names)
    gradle = check.read(gradle_path).decode()
    assert "storePassword = \"batterypro\"" not in gradle
print("Sanitized source archive successfully.")

#!/usr/bin/env python3
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import os, re, sys

archive = Path(sys.argv[1])
tmp = archive.with_suffix(".sanitized.zip")
gradle_path = "app/build.gradle.kts"
manifest_path = "app/src/main/AndroidManifest.xml"

with ZipFile(archive) as src:
    files = [
        (info, src.read(info.filename))
        for info in src.infolist()
        if Path(info.filename).name.lower() not in {"bp.keystore", "bp.jks"}
    ]

names = {info.filename for info, _ in files}
if gradle_path not in names or manifest_path not in names:
    raise SystemExit("Required Android project files were not found in BatteryPro.zip")

out = []
for info, data in files:
    name = info.filename
    if name == gradle_path:
        text = data.decode("utf-8")

        # Remove every previous copy of the CI signing declarations.
        text = re.sub(
            r'(?ms)^\s*val releaseStorePath = System\.getenv\("BP_KEYSTORE_PATH"\)\n'
            r'\s*val releaseStorePassword = System\.getenv\("BP_STORE_PASSWORD"\)\n'
            r'\s*val releaseAlias = System\.getenv\("BP_KEY_ALIAS"\)\n'
            r'\s*val releaseKeyPassword = System\.getenv\("BP_KEY_PASSWORD"\)\n'
            r'\s*val hasReleaseSigning = listOf\(\n'
            r'\s*releaseStorePath, releaseStorePassword, releaseAlias, releaseKeyPassword\n'
            r'\s*\)\.all \{ !it\.isNullOrBlank\(\) \}\n?',
            "",
            text
        )

        # Remove any pre-existing signingConfigs block (including embedded passwords).
        text, count = re.subn(
            r'(?ms)^\s*signingConfigs\s*\{.*?^\s*\}\s*(?=buildTypes\s*\{)',
            "",
            text,
            count=1
        )
        if count != 1:
            raise SystemExit("Could not locate the original signingConfigs block")

        # Replace the build types block with CI-only release signing.
        build_types = '''    buildTypes {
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
    }'''
        text, count = re.subn(
            r'(?ms)^\s*buildTypes\s*\{.*?^\s*\}',
            build_types,
            text,
            count=1
        )
        if count != 1:
            raise SystemExit("Could not replace the buildTypes block")

        declarations = '''    val releaseStorePath = System.getenv("BP_KEYSTORE_PATH")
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

'''
        if "android {" not in text:
            raise SystemExit("Android block not found")
        text = text.replace("android {", "android {\n" + declarations, 1)

        if text.count('val releaseStorePath = System.getenv("BP_KEYSTORE_PATH")') != 1:
            raise SystemExit("Signing declarations are not unique")
        if 'storePassword = "batterypro"' in text or 'keyPassword = "batterypro"' in text:
            raise SystemExit("Hard-coded signing password remains")
        data = text.encode("utf-8")

    elif name == manifest_path:
        text = data.decode("utf-8")
        text = re.sub(
            r'android:allowBackup="true"',
            'android:allowBackup="false"',
            text
        )
        if 'android:allowBackup="false"' not in text:
            text = text.replace(
                "<application",
                '<application android:allowBackup="false"',
                1
            )
        data = text.encode("utf-8")

    out.append((info, data))

with ZipFile(tmp, "w", ZIP_DEFLATED) as dst:
    for info, data in out:
        dst.writestr(info, data)

os.replace(tmp, archive)

with ZipFile(archive) as check:
    names = check.namelist()
    if any(Path(n).name.lower() in {"bp.keystore", "bp.jks"} for n in names):
        raise SystemExit("Embedded signing key still exists in source archive")
    gradle = check.read(gradle_path).decode("utf-8")
    if gradle.count('val releaseStorePath = System.getenv("BP_KEYSTORE_PATH")') != 1:
        raise SystemExit("Final Gradle file has invalid signing declarations")
print("Sanitized source archive successfully.")

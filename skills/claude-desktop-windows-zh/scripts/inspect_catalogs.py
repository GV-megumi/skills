#!/usr/bin/env python3
"""Read-only inventory of Claude Desktop language resources (stdlib only)."""
import argparse
import hashlib
import json
from pathlib import Path
import re


CATALOGS = {
    "desktop": Path(),
    "frontend": Path("ion-dist/i18n"),
    "dynamic": Path("ion-dist/i18n/dynamic"),
    "statsig": Path("ion-dist/i18n/statsig"),
}
ARRAY = re.compile(r'\[\s*"en-US"(?:\s*,\s*"[A-Za-z0-9-]+")+\s*\]')
BASE_LOCALES = {"en-US", "de-DE", "fr-FR", "ko-KR", "ja-JP", "es-419", "es-ES", "it-IT", "hi-IN", "pt-BR", "id-ID"}


def dictionary(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    if not isinstance(data, dict):
        raise ValueError("Catalog must be a JSON object")
    return data


def digest(path):
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest().upper()


def inventory(resources, language):
    result = {"read_only": True, "resources": str(resources), "language": language, "catalogs": [], "core_sha256": {}, "whitelists": [], "errors": []}
    for name, relative in CATALOGS.items():
        directory = resources / relative
        english_path = directory / "en-US.json"
        chinese_path = directory / f"{language}.json"
        entry = {"catalog": name, "english_exists": english_path.is_file(), "translated_exists": chinese_path.is_file()}
        try:
            english = dictionary(english_path) if english_path.is_file() else None
            translated = dictionary(chinese_path) if chinese_path.is_file() else {}
            entry["translated_keys"] = len(translated)
            if english is not None:
                missing = sorted(english.keys() - translated.keys())
                same = [key for key in english.keys() & translated.keys() if translated[key] == english[key]]
                entry.update(english_keys=len(english), missing_keys=missing, missing_count=len(missing), same_as_english_count=len(same), chinese_text_count=sum(bool(re.search(r"[\u3400-\u9fff]", str(translated.get(key, "")))) for key in english))
                entry["missing_examples"] = {key: english[key] for key in missing[:8]}
            else:
                entry["coverage"] = "unknown: no English baseline"
        except (OSError, ValueError) as error:
            entry["error"] = str(error)
            result["errors"].append({"path": str(directory), "error": str(error)})
        result["catalogs"].append(entry)

    for name, source in {"app.asar": resources / "app.asar", "Claude.exe": resources.parent / "Claude.exe"}.items():
        result["core_sha256"][name] = digest(source) if source.is_file() else None
    assets = resources / "ion-dist/assets"
    files = sorted(assets.rglob("*.js")) if assets.is_dir() else []
    result["frontend_js_count"] = len(files)
    for source in files:
        try:
            text = source.read_text(encoding="utf-8-sig")
            for match in ARRAY.finditer(text):
                values = json.loads(match.group())
                if not BASE_LOCALES.issubset(values):
                    continue
                result["whitelists"].append({"file": str(source.relative_to(resources)), "count": len(values), "language_occurrences": values.count(language), "values": values})
        except (OSError, UnicodeError, ValueError) as error:
            result["errors"].append({"path": str(source), "error": str(error)})
    result["whitelist_scope"] = "Recognizes historical en-US-first string arrays only; no matches means unresolved, not proof of absent support."
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resources", type=Path, required=True)
    parser.add_argument("--language", default="zh-CN")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", args.language):
        parser.error("Language must be a locale code, not a path")
    resources = args.resources.resolve(strict=True)
    if not resources.is_dir():
        parser.error("Resources must be a directory")
    if args.output and args.output.resolve().is_relative_to(resources):
        parser.error("Write reports outside the inspected resources directory")
    result = inventory(resources, args.language)
    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output + "\n", encoding="utf-8")
    print(output)
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

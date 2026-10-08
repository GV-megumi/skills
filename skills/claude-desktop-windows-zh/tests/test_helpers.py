"""Deterministic tests using synthetic resources; never mutate a real app."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("inspect_catalogs", SKILL / "scripts/inspect_catalogs.py")
inventory_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory_module)

FORMATTER = """
export function u() {
  return {formatters:{getMessageFormat(message) {
    let ast=[];
    if(message.includes('BROKEN_TAG')) throw new Error('UNMATCHED_CLOSING_TAG');
    if(message.includes('TAGS_GOOD')) return {getAst:()=>[{type:8,value:'link',children:[{type:1,value:'x'}]},{type:8,value:'link',children:[{type:1,value:'y'}]}]};
    if(message.includes('TAGS_MOVED')) return {getAst:()=>[{type:8,value:'link',children:[{type:1,value:'x'},{type:1,value:'y'}]},{type:8,value:'link',children:[]}]};
    const pattern=/\\{([a-z]+)(?:, plural, one \\{[^}]*\\} other \\{[^}]*\\})?\\}/g;
    for(const match of message.matchAll(pattern)) {
      if(match[0].includes('plural')) ast.push({type:6,value:match[1],offset:0,pluralType:'cardinal',options:{one:{value:[]},other:{value:[]}}});
      else ast.push({type:1,value:match[1]});
    }
    if(message.includes('SELECT_BAD')) ast=[{type:6,value:'count',offset:0,pluralType:'cardinal',options:{other:{value:[]}}}];
    return {getAst:()=>ast};
  }}};
}
"""


class Helpers(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.resources = self.root / "app/resources"
        self.assets = self.resources / "ion-dist/assets/v1"
        self.assets.mkdir(parents=True)
        self.frontend = self.resources / "ion-dist/i18n"
        self.frontend.mkdir()
        (self.assets / "vendor-intl-test.js").write_text(FORMATTER, encoding="utf-8")
        (self.assets / "package.json").write_text('{"type":"module"}', encoding="utf-8")
        self.write(self.frontend / "en-US.json", {"one": "Hi {name}", "count": "{count, plural, one {# session} other {# sessions}}"})
        self.write(self.frontend / "zh-CN.json", {"one": "你好 {name}"})

    def write(self, path, data):
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def node(self, *args):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js unavailable")
        return subprocess.run([node, str(SKILL / "scripts/validate_messages.mjs"), "--resources", str(self.resources), "--catalog", "frontend", *args], capture_output=True, encoding="utf-8")

    def test_inventory_missing_and_optional_catalogs(self):
        before = (self.frontend / "zh-CN.json").read_bytes()
        report = inventory_module.inventory(self.resources, "zh-CN")
        frontend = next(x for x in report["catalogs"] if x["catalog"] == "frontend")
        self.assertEqual(frontend["missing_keys"], ["count"])
        dynamic = next(x for x in report["catalogs"] if x["catalog"] == "dynamic")
        self.assertFalse(dynamic["english_exists"])
        self.assertIn("unknown", dynamic["coverage"])
        self.assertEqual(before, (self.frontend / "zh-CN.json").read_bytes())

    def test_inventory_duplicate_json(self):
        (self.frontend / "zh-CN.json").write_text('{"one":"甲","one":"乙"}', encoding="utf-8")
        self.assertTrue(inventory_module.inventory(self.resources, "zh-CN")["errors"])

    def test_inventory_whitelist_and_core_hashes(self):
        values = sorted(inventory_module.BASE_LOCALES - {"en-US"})
        values = ["en-US", *values, "zh-CN"]
        (self.assets / "main.js").write_text("var locales=" + json.dumps(values), encoding="utf-8")
        (self.resources / "app.asar").write_bytes(b"synthetic")
        report = inventory_module.inventory(self.resources, "zh-CN")
        self.assertEqual(report["whitelists"][0]["language_occurrences"], 1)
        self.assertIsNotNone(report["core_sha256"]["app.asar"])

    def test_missing_rejected(self):
        result = self.node("--messages", str(self.frontend / "zh-CN.json"))
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["missing_keys"], ["count"])

    def test_good_translation_passes(self):
        self.write(self.root / "prepared.json", {"one": "你好 {name}", "count": "{count, plural, one {# 个会话} other {# 个会话}}"})
        result = self.node("--messages", str(self.root / "prepared.json"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["passed"])

    def test_renamed_parameter_rejected(self):
        self.write(self.root / "prepared.json", {"one": "你好 {person}", "count": "{count, plural, one {# 个会话} other {# 个会话}}"})
        result = self.node("--messages", str(self.root / "prepared.json"))
        self.assertEqual(result.returncode, 1)
        self.assertIn({"key": "one", "kind": "structure"}, json.loads(result.stdout)["failures"])

    def test_selector_loss_and_parse_failure_rejected(self):
        self.write(self.root / "prepared.json", {"one": "BROKEN_TAG", "count": "SELECT_BAD"})
        result = self.node("--messages", str(self.root / "prepared.json"))
        failures = json.loads(result.stdout)["failures"]
        self.assertEqual(result.returncode, 1)
        self.assertEqual({x["kind"] for x in failures}, {"parse", "structure"})

    def test_duplicate_rejected_by_node(self):
        (self.root / "prepared.json").write_text('{"one":"你好 {name}","one":"替换"}', encoding="utf-8")
        result = self.node("--messages", str(self.root / "prepared.json"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("Duplicate JSON key", result.stderr)

    def test_duplicate_tag_subtrees_are_not_flattened(self):
        self.write(self.frontend / "en-US.json", {"tags": "TAGS_GOOD"})
        self.write(self.root / "prepared.json", {"tags": "TAGS_MOVED"})
        result = self.node("--messages", str(self.root / "prepared.json"))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["failures"], [{"key": "tags", "kind": "structure"}])

    def test_no_report_write_inside_resources(self):
        report = self.resources / "report.json"
        result = self.node("--messages", str(self.frontend / "zh-CN.json"), "--output", str(report))
        self.assertEqual(result.returncode, 1)
        self.assertFalse(report.exists())

    def test_only_changed_messages_compared_and_removals_rejected(self):
        self.write(self.frontend / "zh-CN.json", {"one": "旧译 {person}", "legacy": "保留"})
        self.write(self.root / "prepared.json", {"one": "旧译 {person}", "count": "{count, plural, one {# 个会话} other {# 个会话}}"})
        result = self.node("--messages", str(self.root / "prepared.json"), "--compare-to", str(self.frontend / "zh-CN.json"))
        report = json.loads(result.stdout)
        self.assertEqual(report["structure_compared"], 1)
        self.assertEqual(report["removed_previous_keys"], ["legacy"])
        self.assertEqual(result.returncode, 1)


if __name__ == "__main__":
    unittest.main()

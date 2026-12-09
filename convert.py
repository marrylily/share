import json
import re
import sys
from collections import Counter
from pathlib import Path


SOURCE_PATH = Path("rule/surge/emby.list")
JSON_PATH = Path("rule/emby.json")
YAML_PATH = Path("rule/Cash/Egern/emby.yaml")

# Surge rule type -> sing-box headless-rule field. Insertion order is the JSON field order.
RULE_FIELDS = (
    ("DOMAIN", "domain"),
    ("DOMAIN-SUFFIX", "domain_suffix"),
    ("DOMAIN-KEYWORD", "domain_keyword"),
    ("IP-CIDR", "ip_cidr"),
    ("IP-CIDR6", "ip_cidr"),
)
RULE_TYPE_MAP = dict(RULE_FIELDS)

# Surge allows a trailing " # comment" on a rule line. The value itself must not keep it.
INLINE_COMMENT = re.compile(r"\s+#.*$")

YAML_HEADER = """\
# Auto-generated from rule/surge/emby.list
# Do not edit manually; GitHub Actions rebuilds this file when the Surge list changes.
"""


def strip_inline_comment(text: str) -> str:
    return INLINE_COMMENT.sub("", text).strip()


def parse_surge_rules(source_text: str) -> tuple[dict[str, list[str]], list[str]]:
    """Return sing-box fields and Clash payload lines from a Surge rule list.

    Whole-line comments are kept in the Clash payload as comments. Trailing
    inline comments are discarded so domains and CIDRs stay clean.
    """
    rules: dict[str, list[str]] = {field: [] for _, field in RULE_FIELDS}
    seen: set[tuple[str, str]] = set()
    yaml_lines: list[str] = []

    for line_number, raw_line in enumerate(source_text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            yaml_lines.append("")
            continue
        if line.startswith("#"):
            yaml_lines.append(f"  {line}")
            continue
        if line.startswith("//"):
            yaml_lines.append(f"  # {line[2:].strip()}")
            continue

        rule_type, separator, rest = line.partition(",")
        if not separator:
            print(f"Skip line {line_number}: missing comma")
            continue

        surge_type = rule_type.strip().upper()
        key = RULE_TYPE_MAP.get(surge_type)
        if key is None:
            print(f"Skip line {line_number}: unsupported rule type {rule_type}")
            continue

        parts = [part.strip() for part in strip_inline_comment(rest).split(",") if part.strip()]
        if not parts:
            print(f"Skip line {line_number}: empty value")
            continue

        value = parts[0]
        if any(char.isspace() for char in value) or "#" in value:
            raise ValueError(
                f"Line {line_number}: rule value still contains a comment or whitespace: {value!r}"
            )

        if (key, value) in seen:
            continue
        seen.add((key, value))
        rules[key].append(value)

        clash_rule = f"{surge_type},{value}"
        if surge_type in {"IP-CIDR", "IP-CIDR6"} and any(part.lower() == "no-resolve" for part in parts[1:]):
            clash_rule += ",no-resolve"
        yaml_lines.append(f"  - {clash_rule}")

    while yaml_lines and yaml_lines[0] == "":
        yaml_lines.pop(0)
    while yaml_lines and yaml_lines[-1] == "":
        yaml_lines.pop()

    return {key: values for key, values in rules.items() if values}, yaml_lines


def render_yaml(yaml_lines: list[str]) -> str:
    return YAML_HEADER + "payload:\n" + "\n".join(yaml_lines) + "\n"


def load_source() -> tuple[dict[str, list[str]], list[str]]:
    if not SOURCE_PATH.exists():
        raise FileNotFoundError(f"Source rule file not found: {SOURCE_PATH}")
    rule, yaml_lines = parse_surge_rules(SOURCE_PATH.read_text(encoding="utf-8"))
    if not rule:
        raise ValueError(f"No supported rules found in {SOURCE_PATH}")
    return rule, yaml_lines


def write_outputs(rule: dict[str, list[str]], yaml_lines: list[str]) -> None:
    payload_rules = [line for line in yaml_lines if line.startswith("  - ")]
    total = sum(len(values) for values in rule.values())
    if len(payload_rules) != total:
        raise ValueError(f"Clash payload has {len(payload_rules)} rules but JSON has {total}")

    payload = {
        "version": 1,
        "rules": [rule],
    }
    JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    YAML_PATH.parent.mkdir(parents=True, exist_ok=True)
    YAML_PATH.write_text(render_yaml(yaml_lines), encoding="utf-8", newline="\n")

    summary = ", ".join(f"{len(values)} {key}" for key, values in rule.items())
    print(f"Generated {JSON_PATH} and {YAML_PATH} from {SOURCE_PATH} ({total} rules: {summary})")


def _as_list(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(item) for item in value]
    raise TypeError(f"Unexpected rule value type: {type(value).__name__}")


def rules_from_decompiled(data: dict) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {field: [] for _, field in RULE_FIELDS}

    def walk(rule: dict) -> None:
        if rule.get("type") == "logical":
            for child in rule.get("rules") or []:
                if isinstance(child, dict):
                    walk(child)
            return
        for field in found:
            found[field].extend(_as_list(rule.get(field)))

    for rule in data.get("rules") or []:
        if isinstance(rule, dict):
            walk(rule)
    return {key: values for key, values in found.items() if values}


def check_decompiled(decompiled_path: Path) -> None:
    expected, yaml_lines = load_source()
    actual = rules_from_decompiled(json.loads(decompiled_path.read_text(encoding="utf-8")))
    fields = list(dict.fromkeys([*expected.keys(), *actual.keys()]))
    failed = False

    for field in fields:
        expected_values = expected.get(field, [])
        actual_values = actual.get(field, [])
        expected_count = Counter(expected_values)
        actual_count = Counter(actual_values)
        missing = list((expected_count - actual_count).elements())
        extra = list((actual_count - expected_count).elements())
        if missing or extra or len(expected_values) != len(actual_values):
            failed = True
            print(f"{field}: expected {len(expected_values)}, srs has {len(actual_values)}")
            for value in missing:
                print(f"  missing {value}")
            for value in extra:
                print(f"  extra {value!r}")

    yaml_text = YAML_PATH.read_text(encoding="utf-8") if YAML_PATH.exists() else ""
    expected_yaml = render_yaml(yaml_lines)
    if yaml_text != expected_yaml:
        failed = True
        print(f"{YAML_PATH} does not match the Surge source")

    if failed:
        raise SystemExit(1)

    total = sum(len(values) for values in expected.values())
    summary = ", ".join(f"{len(values)} {key}" for key, values in expected.items())
    print(f"emby.srs and emby.yaml match {SOURCE_PATH} ({total} rules: {summary})")


def main(argv: list[str]) -> None:
    if len(argv) >= 2 and argv[1] == "--check":
        if len(argv) != 3:
            raise SystemExit("usage: python convert.py --check <decompiled-json>")
        check_decompiled(Path(argv[2]))
        return

    if len(argv) > 1:
        raise SystemExit("usage: python convert.py [--check <decompiled-json>]")

    write_outputs(*load_source())


if __name__ == "__main__":
    main(sys.argv)

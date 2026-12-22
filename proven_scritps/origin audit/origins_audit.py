"""Report potentially applicable origins for property hostnames.

Fetches hostnames and JSON rules via the Configuration pipeline; the
SR/SS/OHD audit and report steps are present but disabled.
"""
import argparse
import configparser
import csv
import json
import os
import re
import shutil
import sys
import traceback
import warnings
from datetime import datetime

warnings.filterwarnings(
    "ignore",
    message=r"urllib3 v2 only supports OpenSSL",
    module=r"urllib3",
)
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from core.adv_mdt_parsing import AdvMdtParsing
from core.property import Property
from core.configurations import Configuration
from concurrent.futures import ThreadPoolExecutor
from tqdm import tqdm

data = None

def hostname_criterion_matches(criterion, hostname):
    """Return True, False, or None when a criterion cannot be resolved."""
    if criterion.get("name") != "hostname":
        return None
    if "*" in hostname or "?" in hostname:
        return None
    options = criterion.get("options", {})
    values = options.get("values")
    operator = options.get("matchOperator")
    if not isinstance(values, list) or operator not in ("IS_ONE_OF", "IS_NOT_ONE_OF"):
        return None
    matched = False
    uncertain = False
    for value in values:
        if not isinstance(value, str) or "{{" in value or "}}" in value:
            uncertain = True
            continue
        pattern = re.escape(value).replace(r"\*", ".*").replace(r"\?", ".")
        if re.fullmatch(pattern, hostname, flags=re.IGNORECASE):
            matched = True
            break
    if not matched and uncertain:
        return None
    return matched if operator == "IS_ONE_OF" else not matched

def rule_matches_hostname(rule, hostname):
    criteria = rule.get("criteria", [])
    if not criteria:
        return True
    results = [hostname_criterion_matches(criterion, hostname) for criterion in criteria]
    mode = rule.get("criteriaMustSatisfy")
    if mode == "all":
        return False if False in results else None if None in results else True
    if mode == "any":
        return True if True in results else None if None in results else False
    return None

def origin_report_rows(rule, hostnames, path=(), criteria_path=()):
    """Yield candidate origin rows with the full inherited rule conditions."""
    path = (*path, rule["name"])
    criteria = rule.get("criteria", [])
    if criteria:
        criteria_path = (*criteria_path, {
            "rule": rule["name"],
            "criteriaMustSatisfy": rule.get("criteriaMustSatisfy"),
            "criteria": criteria,
        })

    applicable = []
    for hostname, parent_uncertain in hostnames:
        match = rule_matches_hostname(rule, hostname)
        if match is not False:
            applicable.append((hostname, parent_uncertain or match is None))
    if not applicable:
        return

    for behavior in rule.get("behaviors", []):
        if behavior.get("name") != "origin":
            continue
        options = behavior["options"]
        if options.get("originType") == "NET_STORAGE":
            origin = options.get("netStorage", {}).get("downloadDomainName")
        else:
            origin = options.get("hostname")
        if origin is None or origin == "":
            origin = ""
            origin_status = "not configured"
        elif not isinstance(origin, str):
            raise ValueError("Invalid origin hostname in rule " + " / ".join(path))
        elif "{{" in origin or "}}" in origin:
            origin_status = "variable"
        else:
            origin_status = "configured"
        for hostname, is_uncertain in applicable:
            yield (hostname, origin, origin_status, "conditional" if is_uncertain else "hostname match",
                   " / ".join(path), json.dumps(criteria_path, ensure_ascii=False))

    for child in rule.get("children", []):
        yield from origin_report_rows(child, applicable, path, criteria_path)

def remove_overridden_origins(rows):
    """Keep candidates after the last definite match for each hostname."""
    rows = list(rows)
    last_definite = {
        row[0]: index
        for index, row in enumerate(rows)
        if row[3] == "hostname match"
    }
    return [
        row for index, row in enumerate(rows)
        if index >= last_definite.get(row[0], 0)
    ]

def create_origin_report(configurations, output_path):
    """Write candidate hostname/origin mappings for downloaded rule trees."""
    rows = []
    for configuration in configurations:
        version_type = configuration["base_version_type"]
        if configuration[version_type] is None or configuration[version_type] == 0:
            continue
        name = configuration["propertyName"]
        if "hostnames" not in configuration:
            raise ValueError("Hostnames were not fetched for configuration " + name)
        json_path = configuration.get(version_type + "_json")
        if not json_path:
            raise ValueError("Rules were not fetched for configuration " + name)
        with open(json_path, encoding="utf-8") as file:
            rules = json.load(file)["rules"]
        hostnames = [(hostname, False) for hostname in configuration["hostnames"]]
        for row in remove_overridden_origins(origin_report_rows(rules, hostnames)):
            rows.append((name, *row))

    with open(output_path, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("configuration", "hostname", "origin hostname", "origin status", "match",
                         "rule path", "inherited criteria"))
        writer.writerows(rows)

def main(argv=None):
    """Download rule trees and report potential origins per hostname.

    Args:
        argv: Command-line arguments, or None to read them from sys.argv.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edgerc", default="~/.edgerc", help="Path to the Akamai .edgerc file")
    parser.add_argument("--switch-key", default="", help="Akamai account switch key")
    parser.add_argument("--section", default="Default", help="Section in the .edgerc file")
    args = parser.parse_args(argv)

    edgerc_path = os.path.expanduser(args.edgerc)
    # Treat [DEFAULT] as a section too, so its presence can be checked.
    edgerc = configparser.ConfigParser(default_section="")
    edgerc.optionxform = lambda option: option.replace("-", "_")
    try:
        with open(edgerc_path, encoding="utf-8") as file:
            edgerc.read_file(file)
    except OSError as error:
        parser.error(f"cannot read .edgerc file {edgerc_path!r}: {error.strerror}")
    except (configparser.Error, UnicodeError) as error:
        parser.error(f"invalid .edgerc file {edgerc_path!r}: {type(error).__name__}")
    if not edgerc.has_section(args.section):
        parser.error(f"section {args.section!r} not found in .edgerc file {edgerc_path!r}")

    global data
    prop = Property(args.edgerc, args.switch_key, args.section)
    activations = []
    #Bulk fetchign configs
    data = Configuration("",prop,activations, True, None, 5)
    data.get_hostnames_in_config_versions()
    data.get_rules(True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(data.config_json_folder, f"origins_report_{timestamp}.csv")
    create_origin_report(data.configurations, report_path)
    print(f"Report written to: {os.path.abspath(report_path)}")
    shutil.rmtree(os.path.join(data.config_json_folder, "config_json"))


if __name__ == "__main__":
    main()
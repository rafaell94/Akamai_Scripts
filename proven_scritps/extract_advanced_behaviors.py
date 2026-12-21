
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lxml import etree
import hashlib
from core.property import Property
from core.configurations import Configuration
import time
import json
import re

try:
    from openpyxl import Workbook
except ImportError:
    Workbook = None

data = None
unique_behaviors = {}

def has_non_empty_behaviors(behaviors):
    if not isinstance(behaviors, dict) or not behaviors:
        return False

    for value in behaviors.values():
        if value in (None, ""):
            continue
        if isinstance(value, (list, dict, tuple, set)):
            if len(value) > 0:
                return True
            continue
        return True

    return False

def main(args):
    global data
    global unique_behaviors

    start_time = time.time()
    prop = Property("/Users/rlopezso/.edgerc", "", "PNC")
    activations = [""]
    unique_behaviors = {}
    data = Configuration("data/input/config_list.txt", prop, activations, True, "advanced",4, False, False, False, "")
    #data = Configuration("data/input/config_list.txt", prop, activations, True, "advanced",1, "data/logs/1781120562.078197/configurations_data.pkl", False, False, "")
    behavior_results = get_configs_with_behaviors()
    
    counter_of_advanced_behaviors = get_unique_behaviors(behavior_results)
    end_time = time.time()
    elapsed_time = end_time - start_time
    minutes, seconds = divmod(elapsed_time, 60)
    print("The script took {:0>2}:{:05.2f}".format(int(minutes), seconds) + " (minutes:seconds.miliseconds) to complete")
    summary_lines = [
        "The total number of configurations: {}".format(data.totalConfigs),
        "The total number of active configurations: {}".format(data.totalActiveConfigs),
        "The total number of configurations with behaviors: {}".format(len(behavior_results)),
        "Total number of behaviors: {}".format(counter_of_advanced_behaviors),
        "Total number of unique behaviors: {}".format(len(unique_behaviors)),
    ]

    output_dir = data.config_json_folder
    os.makedirs(output_dir, exist_ok=True)
    with open(os.path.join(output_dir, "summary.txt"), "w") as summary_file:
        summary_file.write("\n".join(summary_lines) + "\n")

def get_configs_with_behaviors():
    data.get_rules()
    
    data.get_behaviors(["advanced"])

    behavior_results = []
    for config in data.configurations:
        config_result = {}
        behaviors = config.get("behaviors", {})

        # Keep only configurations that have at least one non-empty behavior value.
        if has_non_empty_behaviors(behaviors):
            config_result["behaviors"] = behaviors
            config_result["propertyName"] = config["propertyName"]
            config_result["base_version_type"] = config['base_version_type']
            config_result[config["base_version_type"]] = config[config["base_version_type"]]
            behavior_results.append(config_result)

    output_dir = data.config_json_folder
    os.makedirs(output_dir, exist_ok=True)

    with open(os.path.join(output_dir, "behavior_report.json"), 'w') as json_file:
                    json.dump(
                            behavior_results, 
                            json_file,
                            indent=2,        # controls spacing
                            sort_keys=True   # optional: sorts keys alphabetically
                        )
    data.save_object()

    return behavior_results

def get_unique_behaviors(behavior_results):
    counter = 0
    for config in behavior_results:
        for key, value in config["behaviors"].items():
            for behavior in value:
                counter += 1
                if "xml" not in behavior or not behavior["xml"]:
                    continue

                pretty_xml = beautify_xml_fragment(behavior["xml"])
                #fp = xml_fingerprint(pretty_xml)
                fp = xml_tag_structure_fingerprint(pretty_xml)

                if fp not in unique_behaviors:
                    unique_behaviors[fp] = {
                        "description": behavior.get("description", ""),
                        "xml": pretty_xml,
                        "xml_lines": pretty_xml.splitlines(),
                        "configs": [],
                        "count" :1
                    }
                else:
                    unique_behaviors[fp]["count"] += 1
                
                property_name = config.get("propertyName")
                if property_name and property_name not in unique_behaviors[fp]["configs"]:
                    unique_behaviors[fp]["configs"].append(property_name)

    sorted_unique_behaviors = sorted(
        unique_behaviors.items(),
        key=lambda item: item[1].get("count", 0),
        reverse=True,
    )

    sorted_output = []
    for fp, behavior in sorted_unique_behaviors:
        entry = {"hash": fp}
        entry.update(behavior)
        sorted_output.append(entry)

    output_dir = data.config_json_folder
    advanced_output_dir = os.path.join(output_dir, "advanced")
    os.makedirs(advanced_output_dir, exist_ok=True)

    for entry in sorted_output:
        description = entry.get("description", "")
        safe_description = sanitize_filename(description)
        if not safe_description:
            safe_description = "no_description"

        xml_filename = f"{safe_description}_{entry.get('hash', '')}.xml"
        xml_rel_path = os.path.join("advanced", xml_filename)
        xml_full_path = os.path.join(output_dir, xml_rel_path)

        with open(xml_full_path, "w") as xml_file:
            xml_file.write(entry.get("xml", ""))

        entry["xml_file"] = xml_rel_path
    
    with open(os.path.join(output_dir, "unique_behavior_report.json"), 'w') as json_file:
                json.dump(
                        sorted_output,
                        json_file,
                        indent=2,        # controls spacing
                        sort_keys=True   # optional: sorts keys alphabetically
                    )

    write_unique_behaviors_excel(sorted_output, os.path.join(output_dir, "unique_behavior_report.xlsx"))

    return counter

def write_unique_behaviors_excel(sorted_output, output_file):
    if Workbook is None:
        print("openpyxl is not installed. Skipping Excel export.")
        print("Install with: pip install openpyxl")
        return

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Unique Behaviors"

    headers = ["hash", "count", "description", "configs", "xml_file"]
    sheet.append(headers)

    for entry in sorted_output:
        sheet.append([
            entry.get("hash", ""),
            entry.get("count", 0),
            entry.get("description", ""),
            ", ".join(entry.get("configs", [])),
            entry.get("xml_file", ""),
        ])

        row_idx = sheet.max_row
        xml_rel_path = entry.get("xml_file", "")
        if xml_rel_path:
            link_cell = sheet.cell(row=row_idx, column=5)
            link_cell.value = xml_rel_path
            link_cell.hyperlink = xml_rel_path
            link_cell.style = "Hyperlink"

    workbook.save(output_file)
    print("Excel report written to " + output_file)

def sanitize_filename(value):
    value = (value or "").strip().lower()
    value = re.sub(r"\s+", "_", value)
    value = re.sub(r"[^a-zA-Z0-9._-]", "", value)
    return value[:80]
            
def beautify_xml_fragment(xml_text: str) -> str:
    wrapped = f"<root>{xml_text}</root>"
    parser = etree.XMLParser(remove_blank_text=True, recover=True)
    root = etree.fromstring(wrapped.encode("utf-8"), parser=parser)

    beautified_parts = []
    for child in root:
        pretty = etree.tostring(child, encoding="unicode", pretty_print=True)
        beautified_parts.append(pretty.strip())

    return "\n".join(beautified_parts)

def xml_fingerprint(xml_text: str) -> str:
    # Your snippets look like fragments, not full documents, so wrap them.
    wrapped = f"<root>{xml_text}</root>"
    parser = etree.XMLParser(remove_blank_text=True, recover=True)
    root = etree.fromstring(wrapped.encode("utf-8"), parser=parser)

    # Canonical XML (without comments so cosmetic comments do not change identity)
    c14n = etree.tostring(root, method="c14n", with_comments=False, exclusive=True)
    return hashlib.sha256(c14n).hexdigest()

def xml_tag_structure_fingerprint(xml_text: str) -> str:
    wrapped = f"<root>{xml_text}</root>"
    parser = etree.XMLParser(remove_blank_text=True, recover=True, remove_comments=True)
    root = etree.fromstring(wrapped.encode("utf-8"), parser=parser)

    def walk(node):
        children = [walk(c) for c in node if isinstance(c.tag, str)]
        return (node.tag, tuple(children))

    structure = tuple(walk(child) for child in root if isinstance(child.tag, str))
    return hashlib.sha256(repr(structure).encode("utf-8")).hexdigest()

def xml_tag_set_fingerprint(xml_text: str) -> str:
    wrapped = f"<root>{xml_text}</root>"
    parser = etree.XMLParser(remove_blank_text=True, recover=True, remove_comments=True)
    root = etree.fromstring(wrapped.encode("utf-8"), parser=parser)

    tags = sorted({el.tag for el in root.iter() if isinstance(el.tag, str) and el.tag != "root"})
    return hashlib.sha256("|".join(tags).encode("utf-8")).hexdigest()

main('')

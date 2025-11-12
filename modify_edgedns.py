import json
import logging
import os
import traceback
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from tqdm import tqdm
from edns import EDNS
from pathlib import Path
class EDGEDNS_updater:

    def __init__(self, zones_path, edgerc_path, switchkeu, comments, ips,  max_threads: int = 7, retries: int = 3 ):
        try:
            self.edns = EDNS(edgerc_path, switchkeu)

            self.ips = ips

            self.comments = comments
            self.max_threads = max_threads
            self.retries = retries

            # logging / artifact folders
            ts = str(datetime.now().timestamp())
            self.workspace = "logs" + "/" + ts

            if not os.path.exists(self.workspace):
                os.makedirs(self.workspace)
            
            self.log_file_name = self.workspace + "/script"
            logging.basicConfig(filename=self.log_file_name + ".log", level=logging.DEBUG)
            self.logfile = open(self.log_file_name + ".txt", "a+", encoding="utf-8")


            self.zones =  []
            self.get_zones(zones_path)

        except Exception as e:
            ex = "".join(traceback.format_exception(None, e, e.__traceback__))
            self._log(f"An error occurred initializing EHN updater ----- {ex}")

    def get_zones(self, filepath):
        try:
            if not os.path.exists(filepath):
                self._log(f"Error opening file {filepath}. It does not exist")
                return

            with open(filepath, newline="", encoding="utf-8") as f:
                for line in f:
                    self.zones.append(line.strip())

        except Exception as e:
            ex = "".join(traceback.format_exception(None, e, e.__traceback__))
            self._log(f"Unrecognized error while reading zone file ----- {ex}")

    def update_zones(self):
        try:
            if not self.zones:
                self._log("There are no rows to process")
                return

            with ThreadPoolExecutor(max_workers=self.max_threads) as executor:
                list(
                    tqdm(
                        executor.map(self.update_zones_helper, self.zones, timeout=300),
                        total=len(self.zones),
                        desc="Updating Zones",
                        unit_scale=True,
                    )
                )
        except Exception as e:
            ex = "".join(traceback.format_exception(None, e, e.__traceback__))
            self._log(f"Error occurred while processing rows ----- {ex}")

    def update_zones_helper(self, zone):
        try:
            attempt = 0
            while attempt < self.retries:
                try:
                    response = self.edns.get_zone_settings(zone)

                    if not isinstance(response, Exception):
                        json_result = response.json()
                        if response.status_code == 200:
                            attempt = 4
                        if response is not None and response.status_code == 200:
                           self.remove_maters(zone, json_result)
                        else:
                            self._log(f": " + zone + " Getting ----- " + json.dumps(
                                    json_result) + "\n")
                    else:
                        ex = ''.join(traceback.format_exception(None, response, response.__traceback__))
                        self._log(f": " + zone + " Getting API CALL Failed ----- " + ex + "\n")

                    self._log(f"Processed zone={zone}")
                    return
                except Exception as inner:
                    attempt += 1
                    if attempt >= self.retries:
                        msg = f"{type(inner).__name__}: {inner}"
                        self._log(
                            f"FAILED after {self.retries} attempts: zone={zone} -> {msg}"
                        )
                    else:
                        self._log(
                            f"Retry {attempt}/{self.retries} for zone={zone}: {inner}"
                        )
                    return
        except Exception as e:
            ex = "".join(traceback.format_exception(None, e, e.__traceback__))
            self._log(
                f"Unexpected error in _process_row_helper for zone={zone} ----- {ex}"
            )
            return

    def remove_maters(self, zone,  zone_data):
        try:
            attempt = 0
            while attempt < self.retries:
                try:
                    new_masters =[]
                    if "masters" in zone_data:
                        # Convert list to set for fast membership check
                        ips_to_remove_set = set(self.ips)
                        new_masters = [
                            ip for ip in zone_data["masters"]
                            if ip not in ips_to_remove_set
                        ]

                        if set(new_masters) != set(zone_data["masters"]):
                            zone_data["masters"] = new_masters
                            zone_data["comment"] = self.comments
                            response = self.edns.update_zone_settings(zone,json.dumps(zone_data))

                            if not isinstance(response, Exception):
                                json_result = response.json()
                                if response.status_code == 200:
                                    attempt = 4
                                if response is not None and response.status_code == 200:
                                    with open("data/output/updated_edns.txt", "a", encoding="utf-8") as f:
                                        f.write(zone + "\n")
                                        f.flush()
                                        os.fsync(f.fileno())
                                    self._log(f":  Updated EDNS ----- " + str(
                                            response.status_code) + " - " + response.reason + "\n")
                                else:
                                    self._log(f":  Getting ----- " + json.dumps(json_result) + "\n")
                            else:
                                ex = ''.join(traceback.format_exception(None, response, response.__traceback__))
                                print("There was an error on the API call" + ex)
                                self._log(f":  Getting API CALL Failed ----- " + ex + "\n")
                        else:
                            with open("data/output/no_update_edns_required.txt", "a", encoding="utf-8") as f:
                                f.write(zone + "\n")
                                f.flush()
                                os.fsync(f.fileno())

                    return
                except Exception as inner:
                    attempt += 1
                    if attempt >= self.retries:
                        msg = f"{type(inner).__name__}: {inner}"
                        self._log(
                            f"FAILED after {self.retries} attempts: remove_maters -> {msg}"
                        )

                    else:
                        self._log(
                            f"Retry {attempt}/{self.retries} for remove_maters: {inner}"
                        )
        except Exception as e:
            ex = "".join(traceback.format_exception(None, e, e.__traceback__))
            self._log(
                f"Unexpected error in _process_row_helper for remove_maters ----- {ex}"
            )

    def _log(self, msg):
        stamp = str(datetime.now())
        try:
            self.logfile.write(f"{stamp}: {msg}\n")
            self.logfile.flush()
        except Exception:
            pass
        try:
            logging.debug(msg)
        except Exception:
            pass

def read_txt_hostnames(file_path: str) -> set[str]:
    hosts = set()
    with open(file_path, encoding="utf-8") as f:
        for line in f:
            hosts.add(line.strip())
    return hosts


def print_set(this_set):
    counter = 1
    for host in this_set:
        print(f"{counter}. {host}")
        counter += 1
    print("\n\n")

# --------------
# Example CLI usage
# --------------
if __name__ == "__main__":
    sp = EDGEDNS_updater(zones_path="data/input/edge_zones.txt", edgerc_path="/Users/rlopezso/.edgerc", switchkeu="F-AC-2178251:1-2RBL", ips=["185.42.190.165", "185.42.190.166"], comments="CHG0268505:  Remove DC04extdnsgm and DC05extdnsgm from all Akamai secondary zones (DC04/DC05 exit work) ", max_threads=3, retries=2)
    open('data/output/updated_edns.txt', 'w').close()
    open('data/output/no_update_edns_required.txt', 'w').close()
    sp.update_zones()
    sp.logfile.flush()
    os.fsync(sp.logfile.fileno())

    original_zones = set(sp.zones)
    updated_exists = Path("data/output/updated_edns.txt")
    not_updated_exists = Path("data/output/no_update_edns_required.txt")
    print("finished updating EDNS zones")
    if updated_exists.is_file() and not_updated_exists.is_file():

        updated_hosts = read_txt_hostnames("data/output/updated_edns.txt")
        NOT_updated_hosts = read_txt_hostnames("data/output/no_update_edns_required.txt")

        not_failed = sorted(updated_hosts | NOT_updated_hosts)
        failed = sorted(original_zones - set(not_failed))

        if updated_hosts:
            print(f"The following EHNs were properly updated.")
            print_set(updated_hosts)

        if NOT_updated_hosts:
            print(f"The following EHNs were properly not updated as there was o change to be applied.")
            print_set(NOT_updated_hosts)

        if failed:
            print(f"The following EHNs failed to update.")
            print_set(failed)

    else:
        print(f"The following EHNs failed to update.")
        print_set(original_zones)


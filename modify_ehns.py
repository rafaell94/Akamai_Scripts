import csv
import json
import logging
import os
import traceback
from dataclasses import dataclass
from datetime import datetime
from typing import List
from concurrent.futures import ThreadPoolExecutor
from tqdm import tqdm
from time import sleep
import random
import tldextract
from cps import Cps
from ehn import EHN
from contract import Contracts
import unicodedata
from pathlib import Path


@dataclass
class Row:
    ehn: str
    old_data: str
    new_data: str

class EHN_updater:

    def __init__(self, csv_path, ehn_path, ehn_key, email, comments, max_threads: int = 7, retries: int = 3, update_field = "slotNumber" ):
        try:
            self.ehn = EHN("/Users/rlopezso/.edgerc", ehn_key)
            #self.contracts = Contracts("/Users/rlopezso/.edgerc", ehn_key)
            #self.cps = Cps("/Users/rlopezso/.edgerc", ehn_key)

            self.rows: List[Row] = []
            self.comments = comments
            self.email = email
            self.max_threads = max_threads
            self.retries = retries
            self.update_field = update_field

            # logging / artifact folders
            ts = str(datetime.now().timestamp())
            self.workspace = "data/logs" + "/" + ts

            if not os.path.exists(self.workspace):
                os.makedirs(self.workspace)
            
            self.log_file_name = self.workspace + "/script"
            logging.basicConfig(filename=self.log_file_name + ".log", level=logging.DEBUG)
            self.logfile = open(self.log_file_name + ".txt", "a+", encoding="utf-8")

            self.get_rows_from_csv(csv_path)
            #self.contracts_list = self.getContracts()
            #self.certificates =  self.getCertificates()
            
        except Exception as e:
            ex = "".join(traceback.format_exception(None, e, e.__traceback__))
            self._log(f"An error occurred initializing EHN updater ----- {ex}")

    def get_rows_from_csv(self, filepath):
        try:
            if not os.path.exists(filepath):
                self._log(f"Error opening file {filepath}. It does not exist")
                return

            with open(filepath, newline="", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                required = ["ehn", "old data", "new data"]
                headers = [h.strip().lower() for h in (reader.fieldnames or [])]
                if headers != required:
                    raise ValueError(f"CSV must contain exactly these headers (in order): {required}")
                for r in reader:
                    self.rows.append(Row(ehn=r["ehn"].strip(), old_data=r["old data"].strip(), new_data=r["new data"].strip()))

        except Exception as e:
            ex = "".join(traceback.format_exception(None, e, e.__traceback__))
            self._log(f"Unrecognized error while reading CSV ----- {ex}")

    def update_ehn(self):
        try:
            if not self.rows:
                self._log("There are no rows to process")
                return

            with ThreadPoolExecutor(max_workers=self.max_threads) as executor:
                list(
                    tqdm(
                        executor.map(self.update_ehn_helper, self.rows, timeout=600),
                        total=len(self.rows),
                        desc="Updating EHNs",
                        unit_scale=True,
                    )
                )
        except Exception as e:
            ex = "".join(traceback.format_exception(None, e, e.__traceback__))
            self._log(f"Error occurred while processing rows ----- {ex}")

    def update_ehn_helper(self, row):
        try:
            attempt = 0
            while attempt < self.retries:
                try:

                    ext = tldextract.extract(row.ehn)
                    record = ext.subdomain  # gsfatsvdgf-eee.sfdfs.fsdf-asd
                    zone = f"{ext.domain}.{ext.suffix}"  # edgekey.net
                    
                    response = self.ehn.get_edge_hostname_by_name(zone, record, False)
                    if not isinstance(response, Exception):
                        json_result = response.json()
                        if response.status_code == 200:
                            attempt = 4
                        if response is not None and response.status_code == 200:
                            if self.is_change_valid(row, json_result[self.update_field]):
                                if  self.update_field in json_result:
                                    if self.update_field == "slotNumber" or self.update_field == "dnsSerial" or self.update_field == "ttl":
                                        json_result[self.update_field] = int(row.new_data)

                                        if self.update_field != "ttl" and "dnsSerial" in json_result:
                                            json_result["dnsSerial"] = int(row.new_data)
                                    else:
                                        json_result[self.update_field] = row.new_data
                                    json_result["comments"] = self.comments
                                
                                self.update_ehn_helper2(zone,record, json_result)
                            self._log(f": " + row.ehn + " Getting ----- " + str(
                                    response.status_code) + " - " + response.reason + "\n")
                        else:
                            self._log(f": " + row.ehn + " Getting ----- " + json.dumps(
                                    json_result) + "\n")
                    else:
                        ex = ''.join(traceback.format_exception(None, response, response.__traceback__))
                        self._log(f": " + row.ehn + " Getting API CALL Failed ----- " + ex + "\n")



                    self._log(f"Processed ehn={row.ehn} old={row.old_data} new={row.new_data}")
                    return
                except Exception as inner:
                    attempt += 1
                    if attempt >= self.retries:
                        msg = f"{type(inner).__name__}: {inner}"
                        self._log(
                            f"FAILED after {self.retries} attempts: ehn={row.ehn} old={row.old_data} new={row.new_data} -> {msg}"
                        )
                    else:
                        self._log(
                            f"Retry {attempt}/{self.retries} for ehn={row.ehn} old={row.old_data} new={row.new_data}: {inner}"
                        )
        except Exception as e:
            ex = "".join(traceback.format_exception(None, e, e.__traceback__))
            self._log(
                f"Unexpected error in _process_row_helper for ehn={row.ehn} old={row.old_data} new={row.new_data} ----- {ex}"
            )

    def update_ehn_helper2(self, zone, record, body):
        try:
            attempt = 0
            while attempt < self.retries:
                try:
                    response = self.ehn.update_edge_hostname(zone, record, self.email, json.dumps(body))
                    print(response.status_code)
                    print(response.text)
                    if not isinstance(response, Exception):
                        json_result = response.json()
                        if response.status_code == 200:
                            attempt = 4
                        if response is not None and (response.status_code == 200 or response.status_code == 202):
                            with open("data/output/updated_ehns.txt", "a", encoding="utf-8") as f:
                                f.write(record + "." + zone + "\n")
                                f.flush()
                                os.fsync(f.fileno())
                            self._log(f":  Updated EHN ----- " + str(
                                    response.status_code) + " - " + response.reason + "\n")
                        else:
                            self._log(f":  Getting ----- " + json.dumps(json_result) + "\n")
                    else:
                        ex = ''.join(traceback.format_exception(None, response, response.__traceback__))
                        print("There was an error on the API call" + ex)
                        self._log(f":  Getting API CALL Failed ----- " + ex + "\n")
                    return
                except Exception as inner:
                    attempt += 1
                    if attempt >= self.retries:
                        msg = f"{type(inner).__name__}: {inner}"
                        self._log(
                            f"FAILED after {self.retries} attempts: update_ehn_helper2 -> {msg}"
                        )
                    else:
                        self._log(
                            f"Retry {attempt}/{self.retries} for update_ehn_helper2: {inner}"
                        )
        except Exception as e:
            ex = "".join(traceback.format_exception(None, e, e.__traceback__))
            self._log(
                f"Unexpected error in _process_row_helper for update_ehn_helper2 ----- {ex}"
            )
    """
        def getContracts(self):
            try:
                attempt = 0
                while attempt < self.retries:
                    try:
                        response = self.contracts.get_contracts()
                        print(response.json)
                        print(response.status_code)
                        if not isinstance(response, Exception):
                            json_result = response.json()
                            if response.status_code == 200:
                                attempt = 4
                            if response is not None and (response.status_code == 200 or response.status_code == 202):
                                self._log(f"Contracts Fetched ----- " + str(response.status_code) + " - " + response.reason + "\n")
                                return json_result
                            else:
                                self._log(f":  Getting Contracts ----- " + json.dumps(json_result) + "\n")
                        else:
                            ex = ''.join(traceback.format_exception(None, response, response.__traceback__))
                            print("There was an error on the Contracts API call" + ex)
                            self._log(f":  Getting Contracts API CALL Failed ----- " + ex + "\n")
                        return None
                    except Exception as inner:
                        attempt += 1
                        if attempt >= self.retries:
                            msg = f"{type(inner).__name__}: {inner}"
                            self._log(
                                f"FAILED after {self.retries} attempts: contracts -> {msg}"
                            )
                        else:
                            self._log(
                                f"Retry {attempt}/{self.retries} for contracts: {inner}"
                            )
            except Exception as e:
                ex = "".join(traceback.format_exception(None, e, e.__traceback__))
                self._log(
                    f"Unexpected error in contracts fetch ----- {ex}"
                )

        def getCertificates(self):
            try:
                certs = {}
                for contract in self.contracts_list:
                    attempt = 0
                    while attempt < self.retries:
                        try:
                            response = self.cps.get_active_certificates(contract)

                            if not isinstance(response, Exception):
                                json_result = response.json()
                                if response.status_code == 200:
                                    attempt = 4
                                if response is not None and (response.status_code == 200 or response.status_code == 202):
                                    self._log(f"Contracts Fetched ----- " + str(response.status_code) + " - " + response.reason + "\n")
                                    merged = {"enrollments": certs.get("enrollments", []) + json_result.get("enrollments", [])}
                                    if certs:
                                        certs = merged
                                    else:
                                        certs = json_result
                                else:
                                    self._log(f":  Getting Certs ----- " + json.dumps(json_result) + "\n")
                            else:
                                ex = ''.join(traceback.format_exception(None, response, response.__traceback__))
                                print("There was an error on the Certs API call" + ex)
                                self._log(f":  Getting Certs API CALL Failed ----- " + ex + "\n")
                            return certs
                        except Exception as inner:
                            attempt += 1
                            if attempt >= self.retries:
                                msg = f"{type(inner).__name__}: {inner}"
                                self._log(
                                    f"FAILED after {self.retries} attempts: certs -> {msg}"
                                )
                            else:
                                self._log(
                                    f"Retry {attempt}/{self.retries} for certs: {inner}"
                                )
            except Exception as e:
                ex = "".join(traceback.format_exception(None, e, e.__traceback__))
                self._log(
                    f"Unexpected error in certs fetch ----- {ex}"
                )
    """
    def is_change_valid(self, row, old_data):
        if (self.update_field == "slotNumber" or self.update_field == "dnsSerial" or self.update_field == "ttl" ) and old_data == int(row.old_data):
            return True
        elif old_data == row.old_data:
            return True
        else:
            return False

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

def normalize_hostname(host: str) -> str:
    if not host:
        return ""
    # Normalize unicode spaces, trim, lower, drop trailing dot, collapse ".."
    host = "".join(" " if unicodedata.category(c) == "Zs" else c for c in host)
    host = host.strip().strip(".").lower()
    while ".." in host:
        host = host.replace("..", ".")
    return host

def read_txt_hostnames(file_path: str) -> set[str]:
    hosts = set()
    with open(file_path, encoding="utf-8") as f:
        for line in f:
            host = normalize_hostname(line)
            if host:
                hosts.add(host)
    return hosts

def read_csv_hostnames(file_path: str) -> set[str]:
    with open(file_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)

        def canonicalize_header(name: str) -> str:
            """
            Normalize a column header: lowercase, replace underscores with spaces,
            and collapse multiple spaces to one.
            """
            return " ".join(name.strip().lower().replace("_", " ").split())

        headers_by_canonical = {
            canonicalize_header(header): header
            for header in (reader.fieldnames or [])
        }

        if "ehn" not in headers_by_canonical:
            raise ValueError(f"CSV missing 'ehn' column. Found: {reader.fieldnames}")

        ehn_key = headers_by_canonical["ehn"]

        hosts = set()
        for row in reader:
            host = normalize_hostname(row.get(ehn_key, ""))
            if host:
                hosts.add(host)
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
    sp = EHN_updater(csv_path="data/input/ehns.csv", ehn_path="/Users/rlopezso/.edgerc", ehn_key="1-6JHGX:1-8BYUX", email="rlopezso@akamai.com", comments="Change Product", max_threads=4, retries=2)
    #print(sp.contracts_list)
    #print(sp.certificates)
    sp.update_ehn()
    sp.logfile.flush()
    os.fsync(sp.logfile.fileno())
    csv_hosts = read_csv_hostnames("data/input/ehns.csv")
    updated_exists = Path("data/output/updated_ehns.txt")

    if updated_exists.is_file():
        txt_hosts = read_txt_hostnames("data/output/updated_ehns.txt")
        failed = sorted(csv_hosts - txt_hosts)

        if txt_hosts:
            print(f"The following EHNs were properly updated.")
            print_set(txt_hosts)

        if failed:
            print(f"The following EHNs failed to update.")
            print_set(failed)

    else:
        print(f"The following EHNs failed to update.")
        print_set(csv_hosts)

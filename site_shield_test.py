import json
import traceback
from dinners_migration import DinnersMigration
from property import Property
from configurations import Configuration
from concurrent.futures import ThreadPoolExecutor
from tqdm import tqdm
import csv

data = None

def build_origin_list():
    global data
    try:
        if data.configurations is not None:
            # start multithreading execution
            with ThreadPoolExecutor() as executor:
                # tqdm helps printing the progress bar
                # the function get_property is iterated by the groups list
                list(tqdm(executor.map(data.look_for_rule_from_file, data.configurations, timeout=600),
                          total=len(data.configurations),
                          desc="Step 3: Processing adv metadata",
                          unit_scale=True))
        else:
            print("Error - Unable to fetch the groups withtin the account")
    except:
        print("Error occurred while fetching the configurations, please check below for more details.")
        traceback.print_exc()

def main(args):
    global data
    prop = Property("/Users/rlopezso/.edgerc", "1-GUVOP:1-2RBL")
    activations = []
    #Executes on all configs of the account
    data = Configuration("can_be_deleted.txt",prop,activations)
    data.get_rules()
    #data.read_modify_config()
    #build_origin_list()
    #data = Configuration("can_be_deleted.txt",prop,activations, False, "origin")
    with open('config_list.csv', mode='w') as config_list:
        config_writer = csv.writer(config_list, delimiter=',', quotechar='"', quoting=csv.QUOTE_MINIMAL)
        for configuration in data.configurations:
            config_writer.writerow([configuration["propertyName"].lower(), str(configuration["is_secure"])])
    #data.get_rules()
    #data.read_modify_config()
    #build_origin_list()



main('')
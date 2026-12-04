"""Script that removes advanced-metadata behaviors from listed properties.

Runs the Configuration pipeline in "advanced" mode to create, update and
activate new property versions on STAGING, dumping the results to del.json.
"""

from property import Property
from configurations import Configuration
import time
import json

data = None

def main(args):
    """Run the advanced-metadata removal workflow and print the elapsed time.

    Args:
        args: Unused.
    """
    start_time = time.time()
    prop = Property("/Users/rlopezso/.edgerc", "1-HTO8D:1-5G3LB")
    activations = ["STAGING"]
    data = Configuration("data/input/config_list.txt", prop, activations, False, "advanced",4, False, False, False, "Log ciphers")
    data.get_rules()
    data.read_modify_config()
    data.create_new_configuration_versions()
    data.update_new_configuration_versions()
    data.activate_configuration_versions("Adding datastream behavior", True, "jgiovann@akamai.com", "na@na.com", list(['rlopezso@akamai.com']))
    with open("del.json", 'w') as json_file:
                    json.dump(
                            data.configurations, 
                            json_file,
                            indent=2,        # controls spacing
                            sort_keys=True   # optional: sorts keys alphabetically
                        )
    data.save_object()
    end_time = time.time()
    elapsed_time = end_time - start_time
    minutes, seconds = divmod(elapsed_time, 60)
    print("The script took {:0>2}:{:05.2f}".format(int(minutes), seconds) + " (minutes:seconds.miliseconds) to complete")


def create_report(path):
    """Write Behavior_Addition.csv summarizing each configuration's results.

    Args:
        path: Folder in which the CSV report is created.
    """
    global data
    debugWriter = open(path+"/Behavior_Addition.csv", "w")

    debugWriter.write("Configuration Name, Property ID, Version Created, Version Created Updated, STAGING Activated, "
                      "PRODUCTION Activated, Base Version, Behavior Present, Product, Cp Code, Base Version Type, Secure\n")
    for configuration in data.configurations:

        if isinstance(configuration["propertyName"], str):
            propertyName= configuration["propertyName"]
        else:
            propertyName = str(configuration["propertyName"])

        if isinstance(configuration["propertyId"], str):
            propertyId = configuration["propertyId"]
        else:
            propertyId = str(configuration["propertyId"])

        if isinstance(configuration["version_created"], str):
            version_created = configuration["version_created"]
        else:
            version_created = str(configuration["version_created"])

        if isinstance(configuration["version_created_updated"], str):
            version_created_updated = configuration["version_created_updated"]
        else:
            version_created_updated = str(configuration["version_created_updated"])

        if isinstance(configuration["STAGING_activated"], str):
            STAGING_activated = configuration["STAGING_activated"]
        else:
            STAGING_activated = str(configuration["STAGING_activated"])

        if isinstance(configuration["PRODUCTION_activated"], str):
            PRODUCTION_activated = configuration["PRODUCTION_activated"]
        else:
            PRODUCTION_activated = str(configuration["PRODUCTION_activated"])

        if isinstance(configuration["base_version"], str):
            base_version = configuration["base_version"]
        else:
            base_version = str(configuration["base_version"])

        if isinstance(configuration["behavior_present"], str):
            behavior_present = configuration["behavior_present"]
        else:
            behavior_present = str(configuration["behavior_present"])

        if isinstance(configuration["cpCode"], str):
            cpCode = configuration["cpCode"]
        else:
            cpCode = str(configuration["cpCode"])

        if isinstance(configuration["productId"], str):
            productId = configuration["productId"]
        else:
            productId = str(configuration["productId"])

        if isinstance(configuration["base_version_type"], str):
            base_version_type = configuration["base_version_type"]
        else:
            base_version_type = str(configuration["base_version_type"])

        if isinstance(configuration["is_secure"], str):
            is_secure = configuration["is_secure"]
        else:
            is_secure = str(configuration["is_secure"])


        line = propertyName + "," + propertyId + "," + version_created + "," + version_created_updated \
               + "," + STAGING_activated + "," + PRODUCTION_activated + "," + base_version + "," + behavior_present \
               + "," + productId + "," + cpCode + "," + base_version_type + "," + is_secure


        debugWriter.write(line + "\n")
    debugWriter.close()

#main('')
def review(args):
    """Build a review-mode Configuration for the listed properties.

    Args:
        args: Unused.
    """
    prop = Property("/Users/rlopezso/.edgerc", "1-HTO8D:1-5G3LB")
    activations = ["STAGING"]
    data = Configuration("data/input/config_list.txt", prop, activations, False, "advanced",4, True, False, False, "Log ciphers")

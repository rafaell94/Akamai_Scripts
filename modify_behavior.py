
from property import Property
from configurations import Configuration
import time

data = None

def main(args):
        start_time = time.time()
        #activate_stg("1-6JHGX")
        #activate_only_stg("1-1CLC", "logs/1613496459.141837/configurations_data.pkl")
        activate_prod("logs/1624397425.287432/configurations_data.pkl", "na@akamai.com", "na@na.com", "1-6JHGX")
        #activate_prod("logs/1613676268.237914/configurations_data.pkl", "jgiovann@akamai.com", "Osezua.Avbuluimen@ny.email.gs.com", "1-1CLC")
        end_time = time.time()
        elapsed_time = end_time - start_time
        minutes, seconds = divmod(elapsed_time, 60)
        print("The script took {:0>2}:{:05.2f}".format(int(minutes), seconds) + " (minutes:seconds.miliseconds) to complete")


#Begins process from scratch and activates to stg
def activate_stg(key):
    global data
    prop = Property("/Users/rlopezso/.edgerc", key)
    activations = ["STAGING"]
    # List fetching configs
    data = Configuration("/Users/rlopezso/PycharmProjects/akam/venv/include/list", prop, activations, False, "report",7, False, False)
    # Bulk fetchign configs
    # data = Configuration("",prop,activations, True,"datastream", 7, False, True)
    data.get_rules()
    data.get_products()
    data.read_modify_config()
    data.create_new_configuration_versions()
    data.update_new_configuration_versions()
    data.activate_configuration_versions("Modifying LDS behavior", True, "jgiovann@akamai.com", "na@na.com", list(['rlopezso@akamai.com']))
    data.save_object()
    create_report(data.config_json_folder)

#it takes a previously saved data file and attempts to activate to stg again.
def activate_only_stg(key,filepath):
    global data
    prop = Property("/Users/rlopezso/.edgerc", key)
    activations = ["STAGING"]
    data = Configuration("/Users/rlopezso/PycharmProjects/akam/venv/include/list", prop, activations, False,
                         "datastream", 7, filepath)
    data.activate_configuration_versions("Adding datastream behavior", True, "jgiovann@akamai.com", "na@na.com", list(['rlopezso@akamai.com']))
    data.save_object()
    create_report(data.config_json_folder)


#activates to prod
def activate_prod(filepath, PR, customer, key):
    global data
    prop = Property("/Users/rlopezso/.edgerc", key)
    activations = ["PRODUCTION"]
    data = Configuration("", prop, activations, False, "report", 7, filepath)
    data.activations = activations
    data.activate_configuration_versions("Modifying LDS behavior", True, PR, customer,list(['rlopezso@akamai.com']))
    data.save_object()
    create_report(data.config_json_folder)

#creates a report
def create_report(path):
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

main('')
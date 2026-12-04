"""Onboarding test script that creates a new property via PAPI.

Builds a Property client for the TCEAST .edgerc section, creates a test
property, and prints the script execution time.
"""
from property import Property
import time
import urllib3
urllib3.disable_warnings()

starttime = time.time()

def deploy():
    """Create the hard-coded test property via the PAPI property wrapper."""
    property = Property("/Users/rlopezso/.edgerc", "", "TCEAST")
    
    configuration = {
        "propertyName": "Onboarding-Test-00001",
        "productId": "prd_Fresca",
        "contractId": "ctr_1-5C13O2",
        "groupId": "grp_315874",
    }

    certificate = {
        "keySize": "2048",
        "keyType": "RSA",
        "secureNetwork": "ENHANCED_TLS",
        "sans": [
            "test.tceast.rafa.cr"
        ],
        "certificateName": "ccm.tceast.rafa.cr",
        "subject": {
            "commonName": "ccm.tceast.rafa.cr",
            "country": "CR",
            "locality": "Alajulea",
            "organization": "Rafa.cr",
            "state": "Alajuela"
        }
    }


    creation = property.create_property(configuration)

    # print(creation.status_code)
    # print(creation.text)
deploy()
endtime = time.time()
print("Start time: " + str(starttime) + " seconds")
print("End time: " + str(endtime) + " seconds")
print("Execution time: " + str(endtime - starttime) + " seconds")
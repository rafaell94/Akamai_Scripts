import importlib
import unittest
from unittest.mock import Mock, patch

import requests

from connection import Connection

with patch("property.Property"):
    bulk_onboard = importlib.import_module("bulk_onboard")


def response(status, body, headers=None):
    result = requests.Response()
    result.status_code = status
    result._content = body.encode()
    result.headers.update(headers or {})
    return result


class OnboardingApiErrorsTest(unittest.TestCase):
    def test_rate_limit_stops_immediate_retries(self):
        connection = Connection.__new__(Connection)
        connection.switchKey = None
        session = Mock()
        session.get.return_value = response(429, "Please try later")
        connection.openapiObj = {"request": session, "baseurl": "https://example.com"}

        result = connection.execute_request("get", "/papi/v1/hostnames", False)

        self.assertEqual(result.status_code, 429)
        self.assertEqual(session.get.call_count, 1)

    def test_error_reports_status_body_and_retry_header(self):
        api_response = response(429, "Please try after 2026-11-25T21:59:01.120Z", {"Retry-After": "30"})
        with patch.object(bulk_onboard.property, "get_hostnames_for_account", return_value=api_response):
            with self.assertRaises(bulk_onboard.OnboardingRequestError) as error:
                bulk_onboard.build_current_onboarded_hostnames()

        self.assertIn("429", str(error.exception))
        self.assertIn("2026-11-25T21:59:01.120Z", str(error.exception))
        self.assertIn("Retry-After: 30", str(error.exception))

    def test_other_http_errors_do_not_get_parsed_as_json(self):
        with patch.object(bulk_onboard.property, "get_hostnames_for_account", return_value=response(503, "Unavailable")):
            with self.assertRaises(bulk_onboard.OnboardingRequestError) as error:
                bulk_onboard.build_current_onboarded_hostnames()
        self.assertIn("503", str(error.exception))
        self.assertIn("Unavailable", str(error.exception))

    def test_success_still_builds_hostname_details(self):
        body = '{"hostnames":{"items":[{"productionCnameTo":"edge.example","groupId":"grp_1","propertyName":"test","propertyId":"prp_1","contractId":"ctr_1","cnameFrom":"www.example"}]}}'
        with patch.object(bulk_onboard.property, "get_hostnames_for_account", return_value=response(200, body)):
            hosts, details = bulk_onboard.build_current_onboarded_hostnames()
        self.assertEqual(hosts[0]["ehn"], "edge.example")
        self.assertEqual(details["www.example"], hosts)

    def test_main_fails_before_reading_csv(self):
        with patch.object(bulk_onboard, "build_current_onboarded_hostnames", side_effect=bulk_onboard.OnboardingRequestError("HTTP 429")), \
             patch.object(bulk_onboard, "read_onboarding_csv") as read_csv, \
             patch.object(bulk_onboard.logging, "error") as log_error, \
             patch.object(bulk_onboard, "printlog"), \
             patch("sys.stderr"):
            with self.assertRaises(SystemExit) as error:
                bulk_onboard.main()
        self.assertEqual(error.exception.code, 1)
        read_csv.assert_not_called()
        log_error.assert_called_once()


if __name__ == "__main__":
    unittest.main()

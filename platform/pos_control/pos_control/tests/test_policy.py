"""Framework-free checks of control-plane rules: run with  pytest pos_control/tests/test_policy.py"""

import unittest

from pos_control import policy


class TestPolicy(unittest.TestCase):
    def test_hostnames(self):
        for good in ("greenfield.example.com", "portal.greenfield.ac.ke", "company.com", "a-b.co.ke"):
            self.assertTrue(policy.is_hostname(good), good)
        for bad in ("http://evil.com", "127.0.0.1", "a/../b.com", "foo..com", "x\\.com", "-a.com", "com", "a.c", "", "a b.com"):
            self.assertFalse(policy.is_hostname(bad), bad)

    def test_platform_hosts(self):
        self.assertTrue(policy.subdomain_of("greenfield.rentals.cloud", "rentals.cloud"))
        self.assertFalse(policy.subdomain_of("evilrentals.cloud", "rentals.cloud"))
        self.assertIn("admin.rentals.cloud", policy.reserved_hosts("rentals.cloud"))
        self.assertIn("rentals.cloud", policy.reserved_hosts("rentals.cloud"))

    def test_several_platform_domains(self):
        bases = ["example.com", "rentals.cloud", "co.rentals.cloud"]
        self.assertEqual(policy.managed_base("greenhill.rentals.cloud", bases), "rentals.cloud")
        self.assertEqual(policy.managed_base("greenhill.co.rentals.cloud", bases), "co.rentals.cloud")  # longest match
        self.assertIsNone(policy.managed_base("portal.greenhill.ac.ke", bases))  # a company's own domain
        reserved = policy.reserved_hosts(*bases)
        self.assertTrue({"www.example.com", "admin.rentals.cloud", "rentals.cloud"} <= reserved)

    def test_shop_addresses(self):
        # acceptance 1: lower case, 3 to 49 characters, starts with a letter, not reserved
        for good in ("mama-mboga", "naivas2", "duka-la-juma"):
            self.assertTrue(policy.SLUG.fullmatch(good) and not policy.reserved_slug(good), good)
        for bad in ("Ab", "-x", "shop_1", "ab", "Mama", "1duka", "x" * 50):
            self.assertFalse(policy.SLUG.fullmatch(bad), bad)
        for reserved in ("admin", "www", "api", "pos", "shop", "demo", "localhost"):
            self.assertTrue(policy.reserved_slug(reserved), reserved)

    def test_transitions(self):
        t = policy.TENANT_TRANSITIONS
        self.assertTrue(policy.can_move(t, "Draft", "Pending Approval"))
        self.assertFalse(policy.can_move(t, "Draft", "Pending"))  # no site job before an operator approves
        self.assertFalse(policy.can_move(t, "Pending Approval", "Pending"))
        self.assertEqual(policy.TENANT_TRANSITIONS["Rejected"], {"Draft"})
        self.assertTrue(policy.can_move(t, "Active", "Active"))
        self.assertFalse(policy.can_move(t, "Draft", "Active"))  # only a finished job activates a shop
        self.assertTrue(policy.can_move(t, "Failed", "Pending"))  # retry
        self.assertTrue(policy.can_move(t, "Active", "Suspended") and policy.can_move(t, "Suspended", "Active"))
        self.assertFalse(policy.can_move(t, "Suspended", "Draft"))
        self.assertFalse(policy.can_move(policy.JOB_TRANSITIONS, "Succeeded", "Running"))
        self.assertEqual(policy.JOB_EFFECT[("Create Site", "Succeeded")], "Active")

    def test_txt_values(self):
        answer = {"Answer": [
            {"name": "_pm-verification.x.com.", "type": 16, "data": '"abc"'},
            {"name": "_pm-verification.x.com.", "type": 16, "data": '"part1" "part2"'},
            {"name": "x.com.", "type": 5, "data": "other.com."},
        ]}
        self.assertEqual(policy.txt_values(answer), ["abc", "part1part2"])
        self.assertEqual(policy.txt_values({"Status": 3}), [])

import unittest
from types import SimpleNamespace

from supermarket_ke.setup.branding import ensure_branding_signature


class FakeDoc(dict):
	def __getattr__(self, name):
		return self.get(name)

	def generate_signature(self):
		self["encryption_key"] = self.get("encryption_key") or "k" * 43
		self["encrypted_signature"] = "signed"


def fake_frappe(doc, doctype_exists=True, fail=False):
	calls = SimpleNamespace(stored=[], passwords=[], logged=[])

	def set_single_value(doctype, values):
		if fail:
			raise RuntimeError("database hiccup")
		calls.stored.append((doctype, values))

	f = SimpleNamespace(
		db=SimpleNamespace(exists=lambda dt, name: doctype_exists, set_single_value=set_single_value),
		get_single=lambda name: doc,
		log_error=lambda **kw: calls.logged.append(kw),
		utils=SimpleNamespace(
			password=SimpleNamespace(set_encrypted_password=lambda *a: calls.passwords.append(a))
		),
	)
	return f, calls


def defaults(**kw):
	d = dict(enabled=1, brand_text="Powered by", brand_name="BrainWise", brand_url="https://nexus.brainwise.me",
			 check_interval=10000, encrypted_signature=None, encryption_key=None)
	d.update(kw)
	return FakeDoc(d)


class TestBrandingSignature(unittest.TestCase):
	def test_missing_signature_is_stored_with_the_defaults(self):
		f, calls = fake_frappe(defaults())
		self.assertTrue(ensure_branding_signature(f))
		(doctype, values), = calls.stored
		self.assertEqual(doctype, "BrainWise Branding")
		self.assertEqual(values["encrypted_signature"], "signed")
		self.assertEqual(values["brand_name"], "BrainWise")
		self.assertEqual(values["enabled"], 1)
		self.assertNotIn("k" * 43, values.values())  # the key itself never goes into the settings table
		self.assertEqual(calls.passwords[0][2], "k" * 43)

	def test_existing_signature_left_alone(self):
		f, calls = fake_frappe(defaults(encrypted_signature="abc"))
		self.assertFalse(ensure_branding_signature(f))
		self.assertEqual(calls.stored, [])

	def test_disabled_or_absent_is_left_alone(self):
		self.assertFalse(ensure_branding_signature(fake_frappe(defaults(enabled=0))[0]))
		self.assertFalse(ensure_branding_signature(fake_frappe(defaults(), doctype_exists=False)[0]))

	def test_a_failure_is_logged_not_raised(self):
		f, calls = fake_frappe(defaults(), fail=True)
		self.assertFalse(ensure_branding_signature(f))
		self.assertEqual(len(calls.logged), 1)


if __name__ == "__main__":
	unittest.main()

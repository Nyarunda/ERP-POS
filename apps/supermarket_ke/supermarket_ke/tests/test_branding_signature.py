import unittest
from types import SimpleNamespace

from supermarket_ke.setup.branding import ensure_branding_signature


class FakeDoc(dict):
	saved = 0

	def save(self, ignore_permissions=False):
		self.saved += 1
		self["encrypted_signature"] = "signed"


def fake_frappe(doc, doctype_exists=True):
	logged = []
	return SimpleNamespace(
		db=SimpleNamespace(exists=lambda dt, name: doctype_exists),
		get_single=lambda name: doc,
		log_error=lambda **kw: logged.append(kw),
		logged=logged,
	)


class TestBrandingSignature(unittest.TestCase):
	def test_missing_signature_is_created(self):
		doc = FakeDoc(enabled=1, encrypted_signature=None)
		self.assertTrue(ensure_branding_signature(fake_frappe(doc)))
		self.assertEqual(doc.saved, 1)
		self.assertEqual(doc["encrypted_signature"], "signed")

	def test_existing_signature_left_alone(self):
		doc = FakeDoc(enabled=1, encrypted_signature="abc")
		self.assertFalse(ensure_branding_signature(fake_frappe(doc)))
		self.assertEqual(doc.saved, 0)

	def test_disabled_or_absent_is_left_alone(self):
		self.assertFalse(ensure_branding_signature(fake_frappe(FakeDoc(enabled=0))))
		self.assertFalse(ensure_branding_signature(fake_frappe(FakeDoc(enabled=1), doctype_exists=False)))

	def test_a_failed_save_is_logged_not_raised(self):
		doc = FakeDoc(enabled=1, encrypted_signature=None)
		doc.save = lambda ignore_permissions=False: (_ for _ in ()).throw(RuntimeError("master key"))
		f = fake_frappe(doc)
		self.assertFalse(ensure_branding_signature(f))
		self.assertEqual(len(f.logged), 1)


if __name__ == "__main__":
	unittest.main()

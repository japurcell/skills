import unittest

from billing.importer import import_upload
from billing.ledger import Ledger


class ImportUploadTests(unittest.TestCase):
    def test_import_preserves_equal_charges(self):
        ledger = Ledger()
        import_upload("upload-1", [15, 15], ledger)
        import_upload("upload-2", [15], ledger)
        self.assertEqual(ledger.charges, [15, 15, 15])

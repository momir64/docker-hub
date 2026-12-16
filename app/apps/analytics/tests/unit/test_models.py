from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.analytics.tests.factories import ShippingCheckpointFactory


class ShippingCheckpointTests(TestCase):
    def test_one_row_per_path(self):
        checkpoint = ShippingCheckpointFactory()
        self.assertEqual((checkpoint.inode, checkpoint.offset), (0, 0))
        with self.assertRaises(IntegrityError), transaction.atomic():
            ShippingCheckpointFactory(path=checkpoint.path)

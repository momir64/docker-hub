import factory

from apps.analytics.models import ShippingCheckpoint


class ShippingCheckpointFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ShippingCheckpoint

    path = factory.Sequence(lambda number: f"/app/logs/app{number}.json.log")

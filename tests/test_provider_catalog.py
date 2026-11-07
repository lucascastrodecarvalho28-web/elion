import pytest

from elion.core.providers.catalog import ProviderCatalog
from elion.core.providers.metadata import ProviderMetadata
from elion.core.providers.metadata_registry import MetadataRegistry
from elion.core.providers.mock import MockAIProvider
from elion.core.usage.models import ProviderPricing
from elion.core.usage.pricing_registry import PricingRegistry


def test_catalog_consulta_identidade_capacidades_e_metadados():
    metadata_registry = MetadataRegistry()
    pricing_registry = PricingRegistry()

    provider = MockAIProvider()
    provider_id = provider.provider_id

    metadata = ProviderMetadata(
        display_name="Mock Model",
        manufacturer="ELION",
    )
    metadata_registry.register(provider_id, metadata)

    catalog = ProviderCatalog(
        metadata_registry=metadata_registry,
        pricing_registry=pricing_registry,
    )

    entry = catalog.describe(provider)

    assert entry.provider_id == provider_id
    assert entry.provider_name == "mock"
    assert entry.model_name == "mock-model"
    assert entry.capabilities == provider.capabilities
    assert entry.metadata == metadata
    assert entry.pricing is None


def test_catalog_consulta_precos_cadastrados():
    metadata_registry = MetadataRegistry()
    pricing_registry = PricingRegistry()

    provider = MockAIProvider()
    provider_id = provider.provider_id

    pricing = ProviderPricing(
        input_price_per_million=1.0,
        output_price_per_million=2.0,
    )
    pricing_registry.register(provider_id, pricing)

    catalog = ProviderCatalog(
        metadata_registry=metadata_registry,
        pricing_registry=pricing_registry,
    )

    entry = catalog.describe(provider)

    assert entry.pricing == pricing


def test_catalog_permite_metadados_ausentes():
    provider = MockAIProvider()

    catalog = ProviderCatalog(
        metadata_registry=MetadataRegistry(),
        pricing_registry=PricingRegistry(),
    )

    entry = catalog.describe(provider)

    assert entry.metadata is None
    assert entry.pricing is None


def test_catalog_rejeita_objeto_que_nao_e_provider():
    catalog = ProviderCatalog(
        metadata_registry=MetadataRegistry(),
        pricing_registry=PricingRegistry(),
    )

    with pytest.raises(TypeError):
        catalog.describe("mock")


def test_catalog_rejeita_registros_invalidos():
    with pytest.raises(TypeError):
        ProviderCatalog(
            metadata_registry="inválido",
            pricing_registry=PricingRegistry(),
        )

    with pytest.raises(TypeError):
        ProviderCatalog(
            metadata_registry=MetadataRegistry(),
            pricing_registry="inválido",
        )

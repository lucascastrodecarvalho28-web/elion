from elion.core.providers.metadata import ProviderMetadata


class MetadataRegistry:
    """Registra e consulta metadados dos providers."""

    def __init__(self) -> None:
        self._metadata: dict[str, ProviderMetadata] = {}

    def register(
        self,
        provider_id: str,
        metadata: ProviderMetadata,
    ) -> None:
        """Cadastra ou atualiza os metadados de um modelo."""

        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ValueError("O identificador do provider não pode ser vazio.")

        if not isinstance(metadata, ProviderMetadata):
            raise TypeError("metadata precisa ser um ProviderMetadata.")

        self._metadata[provider_id] = metadata

    def get(self, provider_id: str) -> ProviderMetadata | None:
        """Consulta os metadados cadastrados para um modelo."""

        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ValueError("O identificador do provider não pode ser vazio.")

        return self._metadata.get(provider_id)

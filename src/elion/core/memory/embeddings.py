from abc import ABC, abstractmethod
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class EmbeddingResult:
    """Representa um vetor gerado por um provedor de embeddings."""

    provider_id: str
    model_id: str
    dimensions: int
    vector: tuple[float, ...]

    def __post_init__(self):
        if not isinstance(self.provider_id, str) or not self.provider_id.strip():
            raise ValueError("provider_id não pode ser vazio.")

        if not isinstance(self.model_id, str) or not self.model_id.strip():
            raise ValueError("model_id não pode ser vazio.")

        object.__setattr__(self, "provider_id", self.provider_id.strip())
        object.__setattr__(self, "model_id", self.model_id.strip())

        if (
            isinstance(self.dimensions, bool)
            or not isinstance(self.dimensions, int)
        ):
            raise TypeError("dimensions precisa ser um inteiro.")

        if self.dimensions < 1:
            raise ValueError("dimensions precisa ser positivo.")

        if not isinstance(self.vector, (tuple, list)):
            raise TypeError("vector precisa ser uma lista ou tupla.")

        vector = tuple(self.vector)

        if len(vector) != self.dimensions:
            raise ValueError(
                "A dimensão declarada não corresponde ao tamanho do vetor."
            )

        normalized_vector = []

        for value in vector:
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
            ):
                raise TypeError("Todos os valores do vetor precisam ser numéricos.")

            number = float(value)

            if not isfinite(number):
                raise ValueError("O vetor não pode conter valores não finitos.")

            normalized_vector.append(number)

        object.__setattr__(self, "vector", tuple(normalized_vector))


class EmbeddingProvider(ABC):
    """Interface independente de fornecedor para geração de embeddings."""

    provider_name: str = "unknown"
    model_name: str = "unknown"

    @property
    def provider_id(self) -> str:
        return self.provider_name

    @property
    def model_id(self) -> str:
        return self.model_name

    @property
    @abstractmethod
    def dimensions(self) -> int:
        """Retorna a dimensão dos vetores gerados."""
        pass

    @abstractmethod
    def generate_embedding(self, text: str) -> EmbeddingResult:
        """Gera um embedding para o texto informado."""
        pass

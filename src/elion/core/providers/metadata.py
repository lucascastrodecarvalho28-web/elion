from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderMetadata:
    """Informações técnicas e descritivas de um modelo."""

    display_name: str
    manufacturer: str | None = None
    description: str | None = None
    context_window_tokens: int | None = None
    max_output_tokens: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.display_name, str) or not self.display_name.strip():
            raise ValueError("O nome de exibição não pode ser vazio.")

        for field_name in ("manufacturer", "description"):
            value = getattr(self, field_name)
            if value is not None and not isinstance(value, str):
                raise TypeError(f"{field_name} precisa ser um texto ou None.")

        for field_name in ("context_window_tokens", "max_output_tokens"):
            value = getattr(self, field_name)

            if value is not None and (
                not isinstance(value, int)
                or isinstance(value, bool)
                or value <= 0
            ):
                raise ValueError(
                    f"{field_name} precisa ser um inteiro positivo ou None."
                )

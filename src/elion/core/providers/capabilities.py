from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderCapabilities:
    """Capacidades conhecidas de um modelo de IA.

    True: capacidade confirmada.
    False: capacidade confirmadamente indisponível.
    None: capacidade ainda não verificada.
    """

    streaming: bool | None = None
    tools: bool | None = None
    vision: bool | None = None
    audio_input: bool | None = None
    audio_output: bool | None = None
    structured_output: bool | None = None

"""Exceções padronizadas do ELION para falhas de provedores."""


class ProviderError(Exception):
    """Erro base para falhas de provedores de IA."""


class ProviderAuthenticationError(ProviderError):
    """Falha de autenticação com o provedor."""


class ProviderConnectionError(ProviderError):
    """Falha de conexão com o provedor."""


class ProviderTimeoutError(ProviderError):
    """Tempo limite excedido durante a comunicação."""


class ProviderRateLimitError(ProviderError):
    """Limite de requisições do provedor atingido."""


class ProviderResponseError(ProviderError):
    """Resposta inválida ou inesperada do provedor."""

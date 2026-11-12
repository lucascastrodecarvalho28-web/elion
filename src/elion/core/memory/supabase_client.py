import os
from urllib.parse import urlparse

from supabase import Client, create_client


def create_supabase_client() -> Client:
    """Cria o cliente Supabase usando credenciais do ambiente."""

    url = os.getenv("SUPABASE_URL", "").strip()
    secret_key = os.getenv("SUPABASE_SECRET_KEY", "").strip()

    if not url:
        raise ValueError(
            "A variável SUPABASE_URL não foi configurada."
        )

    parsed_url = urlparse(url)

    if (
        parsed_url.scheme != "https"
        or not parsed_url.netloc
        or not parsed_url.hostname
        or not parsed_url.hostname.endswith(".supabase.co")
    ):
        raise ValueError("SUPABASE_URL possui formato inválido.")

    if not secret_key:
        raise ValueError(
            "A variável SUPABASE_SECRET_KEY não foi configurada."
        )

    return create_client(url, secret_key)

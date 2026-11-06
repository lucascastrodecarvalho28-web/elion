import sys
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)

from elion.core.execution.metadata import ExecutionMetadata


def test_metadata_com_valores_padrao():
    metadata = ExecutionMetadata()

    assert metadata.provider_id is None
    assert metadata.input_tokens is None
    assert metadata.output_tokens is None
    assert metadata.estimated_cost is None
    assert metadata.duration_ms is None
    assert metadata.status == "unknown"


def test_metadata_registra_execucao_completa():
    metadata = ExecutionMetadata(
        provider_id="deepseek:deepseek-v4-pro",
        input_tokens=500,
        output_tokens=200,
        estimated_cost=0.003,
        duration_ms=1250,
        status="success",
    )

    assert metadata.provider_id == "deepseek:deepseek-v4-pro"
    assert metadata.input_tokens == 500
    assert metadata.output_tokens == 200
    assert metadata.estimated_cost == 0.003
    assert metadata.duration_ms == 1250
    assert metadata.status == "success"


def test_metadata_permite_informacoes_parciais():
    metadata = ExecutionMetadata(
        provider_id="mock:unknown",
        status="success",
    )

    assert metadata.provider_id == "mock:unknown"
    assert metadata.input_tokens is None
    assert metadata.output_tokens is None
    assert metadata.estimated_cost is None
    assert metadata.duration_ms is None
    assert metadata.status == "success"


def test_metadata_registra_falha():
    metadata = ExecutionMetadata(
        provider_id="deepseek:deepseek-v4-pro",
        status="error",
    )

    assert metadata.status == "error"
    assert metadata.input_tokens is None

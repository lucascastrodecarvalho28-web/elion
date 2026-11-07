import pytest

from elion.core.providers.latency import LatencyRegistry


def test_registra_e_consulta_latencia():
    registry = LatencyRegistry()

    registry.record("deepseek:model", 250.0)

    assert registry.get_average("deepseek:model") == 250.0


def test_calcula_media_de_latencia():
    registry = LatencyRegistry()

    registry.record("deepseek:model", 200.0)
    registry.record("deepseek:model", 400.0)

    assert registry.get_average("deepseek:model") == 300.0


def test_consulta_quantidade_de_medicoes():
    registry = LatencyRegistry()

    registry.record("deepseek:model", 200.0)
    registry.record("deepseek:model", 300.0)
    registry.record("deepseek:model", 400.0)

    assert registry.get_count("deepseek:model") == 3


def test_consulta_ultima_medicao():
    registry = LatencyRegistry()

    registry.record("deepseek:model", 200.0)
    registry.record("deepseek:model", 350.0)

    assert registry.get_last("deepseek:model") == 350.0


def test_provider_sem_medicoes_tem_latencia_desconhecida():
    registry = LatencyRegistry()

    assert registry.get_average("unknown:model") is None


def test_rejeita_identificador_vazio():
    registry = LatencyRegistry()

    with pytest.raises(ValueError):
        registry.record(" ", 200.0)


@pytest.mark.parametrize("latency", [-1, float("inf"), float("nan")])
def test_rejeita_latencia_invalida(latency):
    registry = LatencyRegistry()

    with pytest.raises(ValueError):
        registry.record("deepseek:model", latency)


def test_rejeita_latencia_que_nao_seja_numerica():
    registry = LatencyRegistry()

    with pytest.raises(TypeError):
        registry.record("deepseek:model", "rápido")


def test_rejeita_identificador_invalido_na_consulta():
    registry = LatencyRegistry()

    with pytest.raises(ValueError):
        registry.get_average("")

"""Interpretação local e conservadora de solicitações do ELION."""

import re
from dataclasses import dataclass
from math import ceil

from elion.core.routing.task_profile import TaskProfile
from elion.core.usage.models import TokenUsage


CONFIDENCE_THRESHOLD = 0.75

COMPLEX_CUES = (
    "analise profundamente",
    "avaliação completa",
    "arquitetura",
    "auditoria",
    "estratégia",
    "investigue",
    "investigação",
    "múltiplas etapas",
    "riscos",
)

MODERATE_CUES = (
    "compare",
    "comparar",
    "explique",
    "explicar",
    "resuma",
    "resumir",
    "planeje",
    "planejar",
    "organize",
    "organizar",
    "diferenças",
    "vantagens",
    "desvantagens",
    "detalhe",
)

HIGH_URGENCY_CUES = (
    "imediatamente",
    "agora mesmo",
    "com urgência",
    "urgente",
    "o mais rápido possível",
)

TOOL_CUES = (
    "pesquise",
    "pesquisar",
    "procure",
    "buscar",
    "busque",
    "abra",
    "acesse",
    "envie",
    "enviar",
    "crie um lembrete",
    "agende",
    "agenda",
    "execute",
    "consulte",
)

NEGATED_TOOL_PATTERNS = (
    r"\b(?:não|nao)\s+(?:precisa\s+)?pesquise\b",
    r"\b(?:não|nao)\s+(?:precisa\s+)?pesquisar\b",
    r"\b(?:não|nao)\s+(?:quero\s+)?(?:que\s+)?procure\b",
    r"\b(?:não|nao)\s+(?:quero\s+)?(?:que\s+)?busque\b",
    r"\bsem\s+pesquisar\b",
    r"\bsem\s+pesquisa\b",
    r"\bnão\s+precisa\s+usar\s+ferramentas\b",
    r"\bnao\s+precisa\s+usar\s+ferramentas\b",
)

AMBIGUOUS_CUES = (
    "faz isso",
    "faça isso",
    "resolve isso",
    "resolva isso",
    "me ajuda com isso",
    "cuida disso",
    "faz aquilo",
    "faça aquilo",
)

STRUCTURED_OUTPUT_CUES = (
    "em json",
    "formato json",
    "em csv",
    "formato csv",
    "em tabela",
    "formato de tabela",
)

CODING_CUES = (
    "python",
    "programar",
    "programação",
    "código",
    "codigo",
    "script",
    "depurar",
    "debug",
    "corrija o código",
    "corrija o codigo",
    "implemente",
    "implementar",
    "função em",
    "classe em",
)

RESEARCH_CUES = (
    "pesquise",
    "pesquisar",
    "investigue",
    "investigar",
    "verifique",
    "verificar",
    "apure",
    "fontes confiáveis",
    "fontes confiaveis",
    "evidências",
    "evidencias",
)

REASONING_CUES = (
    "calcule",
    "calcular",
    "quanto é",
    "quanto e",
    "resolva a equação",
    "resolva a equacao",
    "raciocínio lógico",
    "raciocinio logico",
    "deduza",
    "deduzir",
    "demonstre",
    "demonstração",
    "demonstracao",
)

INSTRUCTION_FOLLOWING_CUES = (
    "siga exatamente",
    "siga estas instruções",
    "siga estas instrucoes",
    "cumpra os requisitos",
    "respeite os requisitos",
    "obedeça às instruções",
    "obedeca as instrucoes",
    "sem ultrapassar",
    "não altere o formato",
    "nao altere o formato",
)


@dataclass(frozen=True)
class TaskInterpretation:
    """Resultado da classificação local."""

    profile: TaskProfile
    confidence: float
    needs_ai: bool
    reasons: tuple[str, ...]


class TaskInterpreter:
    """Classifica solicitações localmente, sem executar ferramentas."""

    def __init__(self, confidence_threshold: float = CONFIDENCE_THRESHOLD):
        if (
            isinstance(confidence_threshold, bool)
            or not isinstance(confidence_threshold, (int, float))
            or not 0 <= confidence_threshold <= 1
        ):
            raise ValueError("O limite de confiança deve estar entre 0 e 1.")

        self.confidence_threshold = float(confidence_threshold)

    @staticmethod
    def _contains_any(text: str, cues: tuple[str, ...]) -> bool:
        return any(
            re.search(r"(?<!\w)" + re.escape(cue) + r"(?!\w)", text)
            for cue in cues
        )

    @staticmethod
    def _estimate_usage(message: str) -> TokenUsage:
        # Estimativa aproximada: quatro caracteres por token.
        input_tokens = ceil(len(message) / 4) if message else 0
        return TokenUsage(input_tokens=input_tokens, output_tokens=0)

    @staticmethod
    def _has_negated_tool_intent(text: str) -> bool:
        return any(re.search(pattern, text) for pattern in NEGATED_TOOL_PATTERNS)

    @staticmethod
    def _is_tool_intent(text: str) -> bool:
        # Evita confundir menções linguísticas com ordens de execução.
        mention_pattern = (
            r"\b(?:palavra|termo|verbo)\s+"
            r"(?:pesquise|pesquisar|procure|buscar|busque|"
            r"abra|acesse|envie|enviar|agende|execute|consulte)\b"
        )

        if re.search(mention_pattern, text):
            return False

        return TaskInterpreter._contains_any(text, TOOL_CUES)

    @staticmethod
    def _classify_category(text: str) -> str:
        """Classifica a categoria principal da tarefa por regras locais."""

        if TaskInterpreter._contains_any(text, CODING_CUES):
            return "coding"

        if TaskInterpreter._contains_any(text, RESEARCH_CUES):
            return "research"

        if TaskInterpreter._contains_any(text, REASONING_CUES):
            return "reasoning"

        if TaskInterpreter._contains_any(text, INSTRUCTION_FOLLOWING_CUES):
            return "instruction_following"

        return "general_qa"

    def interpret(
        self,
        message: str,
        *,
        required_capabilities: tuple[str, ...] = (),
    ) -> TaskInterpretation:
        if not isinstance(message, str):
            raise TypeError("A mensagem deve ser uma string.")

        normalized = message.strip().lower()

        if not normalized:
            raise ValueError("A mensagem não pode estar vazia.")

        if not isinstance(required_capabilities, (tuple, list)):
            raise TypeError("As capacidades devem ser informadas em uma tupla ou lista.")

        if not all(isinstance(item, str) for item in required_capabilities):
            raise TypeError("Cada capacidade deve ser uma string.")

        # Mantém a lista original para que TaskProfile valide duplicatas.
        capabilities = list(required_capabilities)
        reasons = []

        # Complexidade
        if self._contains_any(normalized, COMPLEX_CUES):
            complexity = "complex"
            confidence = 0.90
            reasons.append("Foram identificados indicadores de análise complexa.")

        elif self._contains_any(normalized, MODERATE_CUES):
            complexity = "moderate"
            confidence = 0.85
            reasons.append("Foram identificados indicadores de análise moderada.")

        else:
            complexity = "simple"
            confidence = 0.80
            reasons.append("Classificação simples por padrão heurístico.")

        # Solicitações com várias etapas
        step_markers = ("primeiro", "depois", "em seguida", "por fim")

        if sum(marker in normalized for marker in step_markers) >= 2:
            complexity = "complex"
            confidence = max(confidence, 0.85)
            reasons.append("Foram identificados marcadores de múltiplas etapas.")

        # Ambiguidade explícita
        if self._contains_any(normalized, AMBIGUOUS_CUES):
            confidence = 0.60
            reasons.append("A solicitação contém referências ambíguas.")

        # Urgência
        if self._contains_any(normalized, HIGH_URGENCY_CUES):
            urgency = "high"
            reasons.append("Foi identificada uma indicação explícita de urgência.")
        else:
            urgency = "normal"
            reasons.append("Nenhuma urgência explícita foi identificada.")

        # Necessidade de ferramentas, sem conceder autorização de execução.
        if (
            not self._has_negated_tool_intent(normalized)
            and self._is_tool_intent(normalized)
            and "tools" not in capabilities
        ):
            capabilities.append("tools")
            reasons.append("Foi identificada uma possível necessidade de ferramenta.")

        # Formato estruturado
        if (
            self._contains_any(normalized, STRUCTURED_OUTPUT_CUES)
            and "structured_output" not in capabilities
        ):
            capabilities.append("structured_output")
            reasons.append("Foi solicitado um formato estruturado.")

        category = (
            "general_qa"
            if self._contains_any(normalized, AMBIGUOUS_CUES)
            else self._classify_category(normalized)
        )

        profile = TaskProfile(
            complexity=complexity,
            urgency=urgency,
            required_capabilities=tuple(capabilities),
            estimated_usage=self._estimate_usage(message),
            category=category,
        )

        return TaskInterpretation(
            profile=profile,
            confidence=confidence,
            needs_ai=confidence < self.confidence_threshold,
            reasons=tuple(reasons),
        )

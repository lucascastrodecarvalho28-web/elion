from dataclasses import dataclass

from elion.core.conversation.models import ConversationMessage


@dataclass(frozen=True)
class ContextAssembly:
    """Organiza o histórico e a mensagem atual para envio ao modelo."""

    max_messages: int = 20

    def __post_init__(self):
        if (
            isinstance(self.max_messages, bool)
            or not isinstance(self.max_messages, int)
        ):
            raise TypeError("max_messages precisa ser um inteiro.")

        if self.max_messages < 1:
            raise ValueError("max_messages precisa ser pelo menos 1.")

    def assemble(
        self,
        history: list[ConversationMessage],
        current_message: str,
    ) -> list[dict[str, str]]:
        """Monta o contexto preservando turnos completos."""

        if not isinstance(history, list):
            raise TypeError("history precisa ser uma lista.")

        if not all(
            isinstance(message, ConversationMessage)
            for message in history
        ):
            raise TypeError("O histórico contém mensagens inválidas.")

        if (
            not isinstance(current_message, str)
            or not current_message.strip()
        ):
            raise ValueError("current_message não pode ser vazio.")

        pairs = []
        index = 0

        while index < len(history) - 1:
            current = history[index]
            following = history[index + 1]

            if current.role == "user" and following.role == "assistant":
                pairs.append([
                    {"role": current.role, "content": current.content},
                    {"role": following.role, "content": following.content},
                ])
                index += 2
            else:
                index += 1
        available_slots = self.max_messages - 1
        selected_pairs = []
        selected_message_count = 0

        for pair in reversed(pairs):
            if selected_message_count + len(pair) > available_slots:
                break

            selected_pairs.append(pair)
            selected_message_count += len(pair)

        selected_pairs.reverse()

        messages = [
            message
            for pair in selected_pairs
            for message in pair
        ]

        messages.append({
            "role": "user",
            "content": current_message.strip(),
        })

        return messages


class ElionAssistant:
    def __init__(self):
        self.name = "ELION"

    def process_message(self, message: str) -> str:
        if not isinstance(message, str):
            return "Erro: a mensagem precisa ser um texto."

        message = message.strip()

        if not message:
            return "Por favor, envie uma mensagem."

        return f"Recebi sua mensagem: {message}"


if __name__ == "__main__":
    assistant = ElionAssistant()

    resposta = assistant.process_message(
        "Olá, ELION!"
    )

    print(resposta)

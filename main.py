from elion.core.assistant import ElionAssistant
from elion.core.providers.factory import create_provider


def iniciar_elion():
    provider = create_provider("mock")
    assistant = ElionAssistant(provider=provider)

    print("=" * 40)
    print("ELION")
    print("Assistente pessoal iniciado.")
    print("Digite 'sair' para encerrar.")
    print("=" * 40)

    while True:
        try:
            mensagem = input("\nVocê: ")

            if mensagem.strip().lower() in {"sair", "exit", "/sair"}:
                print("ELION: Encerrando. Até logo!")
                break

            resposta = assistant.process_message(mensagem)
            print(f"ELION: {resposta}")

        except (KeyboardInterrupt, EOFError):
            print("\nELION: Encerrando.")
            break


if __name__ == "__main__":
    iniciar_elion()
